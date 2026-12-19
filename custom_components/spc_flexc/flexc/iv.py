"""Validation of an explicitly configured FlexC IV."""

import re


def parse_custom_iv(value: object) -> bytes | None:
    """Return a 16-byte IV from strict hexadecimal input, or None if blank."""
    if value is None or value == "":
        return None
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-fA-F]{32}", value) is None:
        raise ValueError(
            "Custom FlexC IV must contain exactly 32 hexadecimal characters"
        )
    return bytes.fromhex(value)
