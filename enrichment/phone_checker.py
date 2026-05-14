"""Check if a phone number is registered on WhatsApp, Telegram, or other messaging services."""
from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx


# Normalize Moroccan phone numbers to international format (+212...)
def normalize_phone(phone: str) -> str:
    """Normalize phone to E.164 format for Morocco (default) or keep international."""
    digits = re.sub(r"[^\d+]", "", phone)
    if not digits:
        return ""
    # Remove leading + for processing
    if digits.startswith("+"):
        return digits
    # Moroccan numbers: 06/07 -> +2126/+2127
    if digits.startswith("0") and len(digits) == 10:
        return "+212" + digits[1:]
    # Already has country code without +
    if digits.startswith("212") and len(digits) == 12:
        return "+" + digits
    # Fallback: prepend +
    if len(digits) >= 10:
        return "+" + digits
    return ""


async def check_whatsapp(client: httpx.AsyncClient, phone: str) -> bool:
    """
    Check WhatsApp presence by querying the wa.me redirect endpoint.
    If the number is on WhatsApp, the page contains 'api.whatsapp.com' or a chat link.
    """
    normalized = normalize_phone(phone)
    if not normalized:
        return False

    # Strip the + for wa.me format
    number = normalized.lstrip("+")
    try:
        resp = await client.get(
            f"https://wa.me/{number}",
            follow_redirects=True,
            timeout=10.0,
        )
        # If WhatsApp returns a page with "send message" it means the number exists
        # A non-existent number shows an error/invalid page
        text = resp.text.lower()
        # Indicators that the number IS on WhatsApp
        if resp.status_code == 200 and ("send message" in text or "message" in text or "chat" in text):
            # Check it's not an error page
            if "phone number shared via url is invalid" in text or "invalid" in text:
                return False
            return True
        return False
    except Exception:
        return False


async def check_telegram(client: httpx.AsyncClient, phone: str) -> bool:
    """
    Check Telegram presence via the t.me resolve endpoint.
    Uses the Telegram API to check if a phone number is registered.
    """
    normalized = normalize_phone(phone)
    if not normalized:
        return False

    try:
        # Telegram's public resolve page for phone numbers
        resp = await client.get(
            f"https://t.me/+{normalized.lstrip('+')}",
            follow_redirects=True,
            timeout=10.0,
        )
        text = resp.text.lower()
        # If the page shows a valid contact/user profile, it's registered
        if resp.status_code == 200:
            # Error indicators
            if "if you have <strong>telegram</strong>" in text and "you can contact" in text:
                return True
            if "tgme_page_title" in text:
                return True
        return False
    except Exception:
        return False


async def check_viber(client: httpx.AsyncClient, phone: str) -> bool:
    """Check Viber by attempting the invite link."""
    normalized = normalize_phone(phone)
    if not normalized:
        return False
    number = normalized.lstrip("+")
    try:
        resp = await client.get(
            f"https://viber.click/{number}",
            follow_redirects=False,
            timeout=8.0,
        )
        # Viber redirects to the app if the number exists
        return resp.status_code in (301, 302, 200)
    except Exception:
        return False


async def check_phone_services(phone: str, services: list[str] | None = None) -> dict[str, bool]:
    """
    Check a phone number against multiple messaging services.
    
    Args:
        phone: Phone number string
        services: List of services to check. Default: ["whatsapp", "telegram"]
                  Options: "whatsapp", "telegram", "viber"
    
    Returns:
        Dict with service names as keys and bool presence as values.
    """
    if not phone or not phone.strip():
        return {}

    if services is None:
        services = ["whatsapp", "telegram"]

    checkers = {
        "whatsapp": check_whatsapp,
        "telegram": check_telegram,
        "viber": check_viber,
    }

    results: dict[str, bool] = {}
    async with httpx.AsyncClient(
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
    ) as client:
        for service in services:
            checker = checkers.get(service)
            if checker:
                results[service] = await checker(client, phone)
                # Small delay between checks to avoid rate limiting
                await asyncio.sleep(0.8)

    return results


async def check_phones_batch(
    leads: list[dict[str, Any]],
    services: list[str] | None = None,
    delay_between: float = 1.5,
    progress_callback=None,
) -> list[dict[str, Any]]:
    """
    Check phone services for a batch of leads.
    Updates each lead dict in-place with a 'phone_services' field.
    
    Args:
        leads: List of lead dicts with 'telephone' field
        services: Services to check
        delay_between: Delay in seconds between each lead check
        progress_callback: Optional callback for progress updates
    """
    import inspect

    total = len(leads)
    checked = 0

    for lead in leads:
        phone = str(lead.get("telephone") or "").strip()
        if not phone:
            lead["phone_services"] = {}
            checked += 1
            continue

        result = await check_phone_services(phone, services=services)
        lead["phone_services"] = result
        checked += 1

        if progress_callback:
            event = {
                "type": "phone_check",
                "checked": checked,
                "total": total,
                "phone": phone[:6] + "***",  # Mask part of number for privacy
                "services": result,
            }
            r = progress_callback(event)
            if inspect.isawaitable(r):
                await r

        await asyncio.sleep(delay_between)

    return leads
