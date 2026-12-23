"""Read-only panel users: CMD_GET_USER_CONFIG with USER_ID 0 (all users).

A ``USER_CONFIG`` record (SPC4300, firmware 3.14.1) has ``USER_ID``, ``GID``,
``NAME``, ``PIN`` (encoded), ``CARD_NO``, ``CARD_ATTRIB``, ``USER_ATTRIB``,
``START_DATE``, ``END_DATE``, ``LANGUAGE``, ``USER_PROFILE_1``..``_5`` and
``WEBPASS_DATA``. ``USER_ID="0"`` returns every user in one reply.

Only the fields of :class:`SpcUser` are taken from a record. ``PIN``,
``CARD_NO``, ``WEBPASS_DATA`` and any other attribute are dropped while the
reply is parsed: they are never kept, logged or shown. Of the card, only
whether the user has one is kept.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .flexml import (
    FlexMLError,
    _build_command_envelope,
    _parse_reply_root,
    _validate_reply,
)

PROFILE_FIELDS = tuple(f"USER_PROFILE_{n}" for n in range(1, 6))
NAME_MAX = 100

# START_DATE and END_DATE are day numbers; 0 means no limit. Day 1 is
# 1 January 2000: on an SPC4300 (3.14.1) the validity period
# 1-24 December 2026 set on the web page reads back as 9832-9855.
SPC_DATE_EPOCH = date(1999, 12, 31)


@dataclass(frozen=True)
class SpcUser:
    """A panel user, without PIN, card number or web password."""

    user_id: int
    name: str
    profiles: tuple[int, ...] = ()
    valid_from: date | None = None
    valid_until: date | None = None
    has_card: bool = False
    language: int | None = None


def build_all_users_command(username: str, password: str) -> str:
    """Build CMD_GET_USER_CONFIG for every user (USER_ID 0)."""
    return _build_command_envelope(
        '<CMD_GET_USER_CONFIG USER_ID="0" />', username, password
    )


def spc_date(value: str | None) -> date | None:
    """Return the date of a panel day number; ``None`` for 0 (no limit)."""
    try:
        days = int(value or "0")
    except ValueError:
        return None
    if days <= 0:
        return None
    try:
        return SPC_DATE_EPOCH + timedelta(days=days)
    except OverflowError:
        return None


def _int_or_none(value: str | None) -> int | None:
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def _public_user(attributes: dict[str, str]) -> SpcUser | None:
    user_id = _int_or_none(attributes.get("USER_ID"))
    if user_id is None or not 1 <= user_id <= 9999:
        return None
    profiles = []
    for key in PROFILE_FIELDS:
        profile = _int_or_none(attributes.get(key))
        if profile:
            profiles.append(profile)
    name = (attributes.get("NAME") or attributes.get("USER_NAME") or "").strip()
    return SpcUser(
        user_id=user_id,
        name=name[:NAME_MAX],
        profiles=tuple(profiles),
        valid_from=spc_date(attributes.get("START_DATE")),
        valid_until=spc_date(attributes.get("END_DATE")),
        # A user without a card reads back as CARD_NO="0".
        has_card=bool((attributes.get("CARD_NO") or "").strip().strip("0")),
        language=_int_or_none(attributes.get("LANGUAGE")),
    )


def parse_users(response: str) -> dict[int, SpcUser]:
    """Parse REPLY_GET_USER_CONFIG into users by ID, dropping all secrets."""
    root = _parse_reply_root(response)
    reply = root.find("REPLY_GET_USER_CONFIG")
    if reply is None:
        raise FlexMLError("REPLY_GET_USER_CONFIG not found")
    _validate_reply(reply, "REPLY_GET_USER_CONFIG")
    users: dict[int, SpcUser] = {}
    for element in reply.iter("USER_CONFIG"):
        user = _public_user(element.attrib)
        if user is not None:
            users[user.user_id] = user
    return users
