from __future__ import annotations

from typing import Any


async def apply_stealth_if_available(page: Any) -> None:
    """Apply stealth patch when playwright-stealth is installed."""
    try:
        from playwright_stealth import Stealth  # type: ignore

        await Stealth().apply_stealth_async(page)
    except Exception:
        # Continue without stealth when dependency is absent or API changes.
        return
