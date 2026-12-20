"""Read-only user profiles: CMD_GET_USER_PROFILE_CONFIG.

A ``USER_PROFILE_CONFIG`` record (SPC4300, firmware 3.14.1) has
``USER_PROFILE_ID``, ``GID``, ``NAME``, ``AREAS`` (16 hex digits, bit ``n-1``
= area ``n``), ``USER_RIGHTS`` and ``USER_RIGHTS2`` (bit meanings not mapped),
``CALENDAR`` (``0`` = none), ``SITE_CODE`` and one ``DOOR<n>`` attribute for
each door the profile has a setting for (values not mapped).

``USER_PROFILE_ID="0"`` returns every profile; without the attribute the panel
answers ``102``. Profiles hold no secrets; only the mapped fields are kept.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .flexml import (
    FlexMLError,
    _build_command_envelope,
    _parse_reply_root,
    _validate_reply,
)

AREA_COUNT = 64
NAME_MAX = 100
DOOR_FIELD = re.compile(r"^DOOR(\d+)$")


@dataclass(frozen=True)
class SpcUserProfile:
    """A user profile as read from the panel."""

    profile_id: int
    name: str
    areas: tuple[int, ...] = ()
    # 0 = the profile is not limited by a calendar.
    calendar: int = 0
    # Doors the profile has a setting for.
    doors: tuple[int, ...] = ()


def build_all_user_profiles_command(username: str, password: str) -> str:
    """Build CMD_GET_USER_PROFILE_CONFIG for every profile (ID 0)."""
    return _build_command_envelope(
        '<CMD_GET_USER_PROFILE_CONFIG USER_PROFILE_ID="0" />', username, password
    )


def areas_from_mask(mask: str | None) -> tuple[int, ...]:
    """Return the area IDs set in a hex area mask (bit n-1 = area n)."""
    try:
        value = int(mask or "0", 16)
    except ValueError:
        return ()
    return tuple(n for n in range(1, AREA_COUNT + 1) if value & (1 << (n - 1)))


def _user_profile(attributes: dict[str, str]) -> SpcUserProfile | None:
    try:
        profile_id = int(attributes.get("USER_PROFILE_ID", ""))
    except ValueError:
        return None
    if profile_id < 1:
        return None
    try:
        calendar = max(int(attributes.get("CALENDAR", "0")), 0)
    except ValueError:
        calendar = 0
    doors = sorted(
        int(match.group(1)) for key in attributes if (match := DOOR_FIELD.match(key))
    )
    return SpcUserProfile(
        profile_id=profile_id,
        name=attributes.get("NAME", "").strip()[:NAME_MAX],
        areas=areas_from_mask(attributes.get("AREAS")),
        calendar=calendar,
        doors=tuple(doors),
    )


def parse_user_profiles(response: str) -> dict[int, SpcUserProfile]:
    """Parse REPLY_GET_USER_PROFILE_CONFIG into profiles by ID."""
    root = _parse_reply_root(response)
    reply = root.find("REPLY_GET_USER_PROFILE_CONFIG")
    if reply is None:
        raise FlexMLError("REPLY_GET_USER_PROFILE_CONFIG not found")
    _validate_reply(reply, "REPLY_GET_USER_PROFILE_CONFIG")
    profiles: dict[int, SpcUserProfile] = {}
    for element in reply.iter("USER_PROFILE_CONFIG"):
        profile = _user_profile(element.attrib)
        if profile is not None:
            profiles[profile.profile_id] = profile
    return profiles
