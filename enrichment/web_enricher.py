from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup


EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
COMPETITOR_KEYWORDS = [
    "doctolib",
    "weda",
    "kine+",
    "logiciel de gestion",
    "espace patient",
    "portail patient",
    "mon compte patient",
    "reserver en ligne",
]
PATIENT_PORTAL_KEYWORDS = [
    "espace patient",
    "portail patient",
    "mon compte",
    "connexion",
    "prendre rendez-vous",
    "rdv",
]


def _extract_social_links(soup: BeautifulSoup) -> tuple[str, str]:
    instagram = ""
    facebook = ""
    for a in soup.find_all("a", href=True):
        href = a["href"]
        low = href.lower()
        if "instagram.com" in low and not instagram:
            instagram = href
        if "facebook.com" in low and not facebook:
            facebook = href
    return instagram, facebook


def _extract_email(html: str, soup: BeautifulSoup) -> str:
    mailto = soup.select_one('a[href^="mailto:"]')
    if mailto and mailto.get("href"):
        return str(mailto["href"]).replace("mailto:", "").strip()

    match = EMAIL_RE.search(html)
    return match.group(0).strip() if match else ""


def _detect_keywords(text: str, keywords: list[str]) -> bool:
    low = text.lower()
    return any(keyword in low for keyword in keywords)


async def _fetch_with_retry(client: httpx.AsyncClient, url: str) -> str:
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            response = await client.get(url, timeout=8.0, follow_redirects=True)
            response.raise_for_status()
            return response.text
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            last_error = exc
            if attempt == 0:
                await asyncio.sleep(1.2)
                continue
            raise
    raise RuntimeError("Failed to fetch") from last_error


def _append_error(log_file: Path, message: str) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write(message + "\n")


async def enrich_leads(leads: list[dict[str, Any]], log_file: str | Path = "enrichment_errors.log") -> list[dict[str, Any]]:
    if not leads:
        return leads

    path = Path(log_file)
    async with httpx.AsyncClient(headers={"User-Agent": "Mozilla/5.0"}) as client:
        for lead in leads:
            website = str(lead.get("site_web") or "").strip()
            lead["has_website"] = bool(website)

            if not website:
                lead["enrichment_status"] = "no_website"
                continue

            try:
                html = await _fetch_with_retry(client, website)
                soup = BeautifulSoup(html, "html.parser")

                email = _extract_email(html, soup)
                insta, fb = _extract_social_links(soup)

                if not lead.get("email") and email:
                    lead["email"] = email
                if not lead.get("instagram") and insta:
                    lead["instagram"] = insta
                if not lead.get("facebook") and fb:
                    lead["facebook"] = fb

                text_blob = " ".join(soup.stripped_strings)
                lead["competitor_detected"] = _detect_keywords(text_blob, COMPETITOR_KEYWORDS)
                lead["has_patient_portal"] = _detect_keywords(text_blob, PATIENT_PORTAL_KEYWORDS)
                lead["enrichment_status"] = "done"
            except Exception as exc:
                lead["enrichment_status"] = "failed"
                _append_error(path, f"{website}\t{type(exc).__name__}\t{exc}")

            await asyncio.sleep(1.0)

    return leads
