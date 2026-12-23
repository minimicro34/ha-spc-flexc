"""Regression cases for the conservative Ethernet totals."""

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.spc_flexc.ethernet_history import (
    MODULUS,
    EthernetHistory,
    EthernetRepairError,
)

START = datetime(2026, 1, 1, tzinfo=UTC)
LATER = START + timedelta(minutes=5)


def sample(tx: int, packets: int, rx: int, received: int) -> dict[str, int]:
    return {
        "TX_BYTES": tx,
        "TX_PACKETS": packets,
        "RX_BYTES": rx,
        "RX_PACKETS": received,
    }


def test_initial_baseline_and_persistence() -> None:
    history = EthernetHistory()
    assert history.observe(sample(100, 10, 200, 20), START) == sample(0, 0, 0, 0)
    assert history.observe(sample(150, 15, 250, 25), LATER) == sample(50, 5, 50, 5)
    restored = EthernetHistory.restore(history.dump())
    assert restored.observe(
        sample(160, 16, 280, 28), LATER + timedelta(minutes=5)
    ) == sample(60, 6, 80, 8)


def test_isolated_tx_bytes_rollover() -> None:
    history = EthernetHistory()
    history.observe(sample(MODULUS - 100, 10, 500, 20), START)
    assert history.observe(sample(50, 15, 550, 25), LATER) == sample(150, 5, 50, 5)


def test_reconnection_does_not_assume_rollover() -> None:
    history = EthernetHistory()
    history.observe(sample(MODULUS - 100, 10, 500, 20), START)
    assert history.observe(sample(50, 15, 550, 25), LATER, continuous=False) == sample(
        0, 5, 50, 5
    )


def test_all_counters_fall() -> None:
    history = EthernetHistory()
    history.observe(sample(MODULUS - 100, 10, 500, 20), START)
    assert history.observe(sample(50, 5, 100, 2), LATER) == sample(50, 5, 100, 2)


def test_observed_boot_even_if_not_all_counters_fall() -> None:
    history = EthernetHistory()
    history.observe(sample(100, 10, 500, 20), START)
    boot = START + timedelta(minutes=1)
    assert history.observe_boot(boot, LATER)
    assert not history.observe_boot(boot, LATER)
    assert not history.observe_boot(START, LATER)
    assert not history.observe_boot(LATER + timedelta(seconds=1), LATER)
    restored = EthernetHistory.restore(history.dump())
    assert restored.last_boot == boot
    assert restored.observe(sample(150, 5, 100, 2), LATER) == sample(150, 5, 100, 2)


def test_unknown_width_and_non_boundary_drop() -> None:
    history = EthernetHistory()
    history.observe(sample(10000, 10, MODULUS - 100, 20), START)
    assert history.observe(sample(50, 15, 50, 25), LATER) == sample(0, 5, 0, 5)


def test_invalid_duplicate_and_long_gap_increases() -> None:
    history = EthernetHistory()
    history.observe(sample(100, 10, 500, 20), START)
    assert history.observe({"TX_BYTES": 200}, LATER) == {}
    assert history.observe(sample(200, 20, 600, 30), START) == {}
    late = START + timedelta(hours=2)
    assert history.observe(sample(300, 30, 700, 40), late) == sample(200, 20, 200, 20)
    assert history.observe(
        sample(350, 35, 750, 45), late + timedelta(minutes=5)
    ) == sample(250, 25, 250, 25)


def test_invalid_storage() -> None:
    assert EthernetHistory.restore(None) == EthernetHistory()
    assert (
        EthernetHistory.restore({"totals": sample(-1, 10, 20, 30), "sampled_at": "bad"})
        == EthernetHistory()
    )
    assert (
        EthernetHistory.restore({"last_boot": "2026-01-01T00:00:00"})
        == EthernetHistory()
    )


def test_delayed_polling_does_not_discard_monotonic_deltas() -> None:
    """A late read, followed by regular reads, must not permanently lose traffic."""
    history = EthernetHistory()
    history.observe(sample(1000, 100, 2000, 200), START)
    assert history.observe(sample(1500, 150, 2800, 280), LATER) == sample(
        500, 50, 800, 80
    )
    late = LATER + timedelta(minutes=11, seconds=30)
    assert history.observe(sample(2700, 270, 4600, 460), late) == sample(
        1700, 170, 2600, 260
    )
    assert history.observe(
        sample(3200, 320, 5400, 540), late + timedelta(minutes=5)
    ) == sample(2200, 220, 3400, 340)


def test_restored_history_counts_positive_deltas_after_long_gap() -> None:
    history = EthernetHistory()
    history.observe(sample(100, 10, 200, 20), START)
    history.observe(sample(150, 15, 250, 25), LATER)
    restored = EthernetHistory.restore(history.dump())
    assert restored.observe(
        sample(350, 35, 550, 55),
        LATER + timedelta(hours=2),
        continuous=False,
    ) == sample(250, 25, 350, 35)


def test_long_gap_does_not_infer_tx_bytes_rollover() -> None:
    history = EthernetHistory()
    history.observe(sample(MODULUS - 100, 10, 500, 20), START)
    assert history.observe(
        sample(50, 15, 550, 25), START + timedelta(minutes=11)
    ) == sample(0, 5, 50, 5)
    assert history.observe(
        sample(100, 20, 600, 30), START + timedelta(minutes=16)
    ) == sample(50, 10, 100, 10)


def test_long_gap_with_unknown_decreases_counts_only_positive_deltas() -> None:
    history = EthernetHistory()
    history.observe(sample(1000, 100, 2000, 200), START)
    assert history.observe(
        sample(1200, 120, 10, 5), START + timedelta(hours=1)
    ) == sample(200, 20, 0, 0)


def test_long_gap_with_dated_boot_counts_only_since_boot() -> None:
    history = EthernetHistory()
    history.observe(sample(100, 10, 500, 20), START)
    late = START + timedelta(hours=1)
    assert history.observe_boot(START + timedelta(minutes=10), late)
    # Some new values exceed the pre-boot sample, but the boot takes priority.
    assert history.observe(sample(150, 15, 100, 2), late) == sample(150, 15, 100, 2)


def test_long_gap_with_all_counters_decreasing_keeps_reset_heuristic() -> None:
    history = EthernetHistory()
    history.observe(sample(1000, 100, 2000, 200), START)
    assert history.observe(
        sample(20, 2, 30, 3), START + timedelta(hours=2), continuous=False
    ) == sample(20, 2, 30, 3)


def test_repair_preview_apply_restore_and_retry() -> None:
    history = EthernetHistory()
    history.observe(sample(100, 10, 200, 20), START)
    history.observe(sample(150, 15, 250, 25), LATER)
    offsets = sample(10, 1, 20, 2)
    original = history.dump()
    preview = history.preview_repair(offsets)
    assert history.dump() == original
    assert preview["after"] == sample(60, 6, 70, 7)
    receipt = history.apply_repair(offsets, preview["confirmation"], LATER)
    assert history.previous == original["previous"]
    assert history.sampled_at == LATER
    restored = EthernetHistory.restore(history.dump())
    later = LATER + timedelta(minutes=5)
    assert restored.observe(sample(160, 16, 280, 28), later) == sample(70, 7, 100, 10)
    assert restored.apply_repair(offsets, preview["confirmation"], later) == receipt
    assert restored.totals == sample(70, 7, 100, 10)


def test_repair_refuses_stale_invalid_and_second_correction() -> None:
    history = EthernetHistory()
    offsets = sample(10, 1, 20, 2)
    with pytest.raises(EthernetRepairError):
        history.preview_repair(offsets)
    history.observe(sample(100, 10, 200, 20), START)
    for invalid in ({}, sample(-1, 1, 2, 3), sample(0, 0, 0, 0)):
        with pytest.raises(EthernetRepairError):
            history.preview_repair(invalid)
    preview = history.preview_repair(offsets)
    history.observe(sample(150, 15, 250, 25), LATER)
    with pytest.raises(EthernetRepairError):
        history.apply_repair(offsets, preview["confirmation"], LATER)
    current = history.preview_repair(offsets)
    history.apply_repair(offsets, current["confirmation"], LATER)
    with pytest.raises(EthernetRepairError):
        history.preview_repair(sample(100, 10, 200, 20))
