"""Conservative, persistent Ethernet traffic estimates."""

import json
from dataclasses import dataclass, field
from datetime import datetime
from hashlib import sha256
from typing import Any

from .const import ETHERNET_COUNTER_INTERVAL
from .flexc.panel_status import ETHERNET_COUNTERS

MODULUS = 2**32
MAX_ROLLOVER_GAP = 2 * ETHERNET_COUNTER_INTERVAL


class EthernetRepairError(ValueError):
    """The requested repair is invalid, stale or already used."""


def _timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value)
    except ValueError:
        return None
    return result if result.tzinfo is not None else None


def _snapshot(value: Any) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    if set(value) != set(ETHERNET_COUNTERS) or any(
        type(count) is not int or count < 0 for count in value.values()
    ):
        return {}
    return dict(value)


@dataclass
class EthernetHistory:
    """Track observed increments, not lifetime panel traffic."""

    previous: dict[str, int] = field(default_factory=dict)
    totals: dict[str, int] = field(default_factory=dict)
    sampled_at: datetime | None = None
    last_boot: datetime | None = None
    repair: dict[str, Any] | None = None

    @classmethod
    def restore(cls, saved: Any) -> "EthernetHistory":
        """Validate stored values before using them."""
        if not isinstance(saved, dict):
            return cls()
        totals = _snapshot(saved.get("totals"))
        previous = _snapshot(saved.get("previous"))
        sampled_at = _timestamp(saved.get("sampled_at"))
        repair = saved.get("repair")
        if repair is not None and not isinstance(repair, dict):
            repair = {}
        last_boot = _timestamp(saved.get("last_boot"))
        if not totals or not previous or sampled_at is None:
            return cls(last_boot=last_boot, repair=repair)
        return cls(previous, totals, sampled_at, last_boot, repair)

    def dump(self) -> dict[str, Any]:
        """Persist diagnostic counters, timestamps and the one-time receipt."""
        return {
            "previous": dict(self.previous),
            "totals": dict(self.totals),
            "sampled_at": self.sampled_at.isoformat() if self.sampled_at else None,
            "last_boot": self.last_boot.isoformat() if self.last_boot else None,
            "repair": self.repair,
        }

    def preview_repair(self, offsets: dict[str, int]) -> dict[str, Any]:
        """Prepare a one-time increase from a complete, unchanged history."""
        if not _snapshot(offsets) or not any(offsets.values()):
            raise EthernetRepairError("invalid_offsets")
        if not self.previous or not self.totals or self.sampled_at is None:
            raise EthernetRepairError("missing_history")
        if self.repair is not None:
            if self.repair.get("offsets") != offsets:
                raise EthernetRepairError("already_repaired")
            return dict(self.repair)
        before = dict(self.totals)
        after = {key: before[key] + offsets[key] for key in before}
        confirmation = sha256(
            json.dumps([self.dump(), offsets], sort_keys=True).encode()
        ).hexdigest()
        return {
            "confirmation": confirmation,
            "offsets": dict(offsets),
            "before": before,
            "after": after,
            "sampled_at": self.sampled_at.isoformat(),
        }

    def apply_repair(
        self, offsets: dict[str, int], confirmation: str, now: datetime
    ) -> dict[str, Any]:
        """Apply once; a repeated confirmation can never add the offsets again."""
        preview = self.preview_repair(offsets)
        if preview.get("confirmation") != confirmation:
            raise EthernetRepairError("stale_confirmation")
        if self.repair is None:
            self.totals = dict(preview["after"])
            self.repair = {**preview, "applied_at": now.isoformat()}
        return dict(self.repair)

    def observe_boot(self, boot: datetime, now: datetime) -> bool:
        """Accept only a new, dated boot event, not an undated replay."""
        if boot > now or (self.last_boot is not None and boot <= self.last_boot):
            return False
        self.last_boot = boot
        return True

    def observe(
        self, counters: dict[str, int], now: datetime, *, continuous: bool = True
    ) -> dict[str, int]:
        """Accumulate observed increases without guessing ambiguous decreases."""
        current = _snapshot(counters)
        if not current:
            return {}
        if self.sampled_at is not None and now <= self.sampled_at:
            return {}
        if not self.totals:
            self.totals = dict.fromkeys(ETHERNET_COUNTERS, 0)
        if self.previous and self.sampled_at is not None:
            elapsed = (now - self.sampled_at).total_seconds()
            boot = (
                self.last_boot is not None and self.sampled_at < self.last_boot <= now
            )
            reset = all(current[key] < self.previous[key] for key in current)
            if boot or reset:
                # The traffic before the reset cannot be recovered.
                for key in current:
                    self.totals[key] += current[key]
            else:
                for key, value in current.items():
                    old = self.previous[key]
                    if value >= old:
                        # A positive delta is a lower bound even after a gap:
                        # an unobserved reset or wrap can only hide traffic.
                        self.totals[key] += value - old
                    elif (
                        continuous
                        and elapsed <= MAX_ROLLOVER_GAP
                        and key == "TX_BYTES"
                        and MODULUS * 9 // 10 <= old < MODULUS
                        and value <= MODULUS // 10
                        and current["TX_PACKETS"] > self.previous["TX_PACKETS"]
                        and all(
                            current[other] >= self.previous[other]
                            for other in current
                            if other != key
                        )
                    ):
                        # Only TX_BYTES has an observed 32-bit rollover.
                        self.totals[key] += MODULUS - old + value
        self.previous = current
        self.sampled_at = now
        return dict(self.totals)
