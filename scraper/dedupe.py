from __future__ import annotations

import re
from typing import Iterable

from rapidfuzz import fuzz


PLACE_ID_RE = re.compile(r"[?&]cid=(\d+)|!1s(0x[0-9a-fA-F:]+)")


def extract_place_id(url: str) -> str:
    match = PLACE_ID_RE.search(url)
    if not match:
        return ""
    for group in match.groups():
        if group:
            return group
    return ""


def dedupe_by_place_id(records: Iterable[dict]) -> list[dict]:
    seen: set[str] = set()
    output: list[dict] = []

    for record in records:
        place_id = str(record.get("place_id") or "").strip()
        if place_id and place_id in seen:
            continue
        if place_id:
            seen.add(place_id)
        output.append(record)

    return output


def fuzzy_is_duplicate(
    name_a: str,
    addr_a: str,
    phone_a: str,
    name_b: str,
    addr_b: str,
    phone_b: str,
    threshold: int = 85,
) -> bool:
    # Same phone number is a strong duplicate signal
    if phone_a and phone_b and phone_a == phone_b:
        return True
    name_score = fuzz.ratio((name_a or "").lower(), (name_b or "").lower())
    addr_score = fuzz.ratio((addr_a or "").lower(), (addr_b or "").lower())
    # Name very similar + address somewhat similar
    if name_score >= threshold and addr_score >= threshold:
        return True
    # Name contains one another and same city-level address
    if name_score >= 70 and addr_score >= 60 and phone_a and phone_b:
        return True
    return False


def dedupe_fuzzy(records: Iterable[dict], threshold: int = 85) -> list[dict]:
    output: list[dict] = []

    for record in records:
        duplicate = False
        for existing in output:
            if fuzzy_is_duplicate(
                str(record.get("nom_cabinet", "")),
                str(record.get("adresse", "")),
                str(record.get("telephone", "")),
                str(existing.get("nom_cabinet", "")),
                str(existing.get("adresse", "")),
                str(existing.get("telephone", "")),
                threshold=threshold,
            ):
                duplicate = True
                break

        if not duplicate:
            output.append(record)

    return output
