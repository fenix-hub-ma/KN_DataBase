from __future__ import annotations

import re
from typing import Any


COUNT_PATTERNS = [
    re.compile(r"(equipe|therapeutes|kinesitherapeutes).{0,30}?([0-9]{1,2})", re.IGNORECASE),
    re.compile(r"([0-9]{1,2})\s*(therapeutes|kines)", re.IGNORECASE),
]

NAME_HINT_RE = re.compile(r"\b(dr\.?|m\.?|mme\.?|mr\.?|kine)\s+[a-zA-Z]{2,}\b", re.IGNORECASE)


def estimate_therapists(lead: dict[str, Any]) -> tuple[int, str]:
    text_parts = [
        str(lead.get("nb_therapeutes_brut") or ""),
        str(lead.get("description") or ""),
        str(lead.get("about_text") or ""),
        str(lead.get("reviews_text") or ""),
    ]
    text = " ".join(text_parts)

    for pattern in COUNT_PATTERNS:
        match = pattern.search(text)
        if match:
            count = int(match.group(2) if match.lastindex and match.lastindex >= 2 else match.group(1))
            return max(1, count), "high"

    name_hints = NAME_HINT_RE.findall(text)
    if len(name_hints) >= 2:
        return min(4, len(name_hints)), "medium"

    nb_avis = int(lead.get("nb_avis") or 0)
    if nb_avis > 200:
        return 5, "estimated"
    if nb_avis > 50:
        return 2, "estimated"
    return 1, "estimated"
