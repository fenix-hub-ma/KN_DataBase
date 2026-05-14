from __future__ import annotations

import re


PHONE_DIGITS_RE = re.compile(r"\D+")


def normalize_phone_morocco(value: str | None) -> str:
    if not value:
        return ""

    digits = PHONE_DIGITS_RE.sub("", value)
    if not digits:
        return ""

    if digits.startswith("212"):
        national = digits[3:]
        return f"+212{national}"

    if digits.startswith("0"):
        return f"+212{digits[1:]}"

    if len(digits) in {9, 10}:
        return f"+212{digits[-9:]}"

    return value.strip()
