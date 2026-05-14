from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path

from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright


def ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def log(msg: str) -> None:
    print(f"[{ts()}] {msg}", flush=True)


async def maybe_accept_consent(page) -> bool:
    candidates = [
        'button:has-text("Tout accepter")',
        'button:has-text("Accepter tout")',
        'button:has-text("I agree")',
        'button:has-text("Accept all")',
    ]
    for selector in candidates:
        btn = page.locator(selector).first
        if await btn.count() > 0:
            try:
                await btn.click(timeout=3000)
                log(f"Consent clicked with selector: {selector}")
                return True
            except Exception as exc:
                log(f"Consent button found but click failed: {exc}")
    return False


async def run(query: str, lat: float, lng: float, headed: bool, max_scrolls: int, out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    context_info = out_dir / "context.json"
    summary_info = out_dir / "summary.json"

    log(f"Starting diagnostic for query='{query}'")
    log(f"Artifacts directory: {out_dir}")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=not headed)
        context = await browser.new_context(locale="fr-FR", timezone_id="Africa/Casablanca")
        page = await context.new_page()

        bias_url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}/@{lat},{lng},13z"
        log(f"Navigating to: {bias_url}")

        stage = "goto"
        try:
            await page.goto(bias_url, wait_until="domcontentloaded", timeout=60000)
            log("DOM content loaded")
        except PlaywrightTimeoutError:
            log("Timeout during page.goto (60s)")
            await page.screenshot(path=str(out_dir / "timeout_goto.png"), full_page=True)
            await context.close()
            await browser.close()
            summary_info.write_text(json.dumps({"ok": False, "stage": stage}, indent=2), encoding="utf-8")
            return 2

        await maybe_accept_consent(page)

        await page.wait_for_timeout(2000)
        await page.screenshot(path=str(out_dir / "after_load.png"), full_page=True)

        feed_count = await page.locator('div[role="feed"]').count()
        place_anchor_count = await page.locator('a[href*="/maps/place/"]').count()

        page_snapshot = {
            "url": page.url,
            "title": await page.title(),
            "feed_count": feed_count,
            "place_anchor_count": place_anchor_count,
        }
        context_info.write_text(json.dumps(page_snapshot, indent=2, ensure_ascii=False), encoding="utf-8")

        log(f"Current URL: {page.url}")
        log(f"Title: {page_snapshot['title']}")
        log(f"Feed nodes: {feed_count}")
        log(f"Place anchors before scroll: {place_anchor_count}")

        # Detect possible anti-bot or challenge pages.
        html_low = (await page.content()).lower()
        challenge_markers = ["captcha", "unusual traffic", "detected unusual", "sorry"]
        challenge_hit = any(marker in html_low for marker in challenge_markers)
        if challenge_hit:
            log("Challenge/CAPTCHA markers detected in page HTML.")
            await page.screenshot(path=str(out_dir / "challenge_detected.png"), full_page=True)

        stage = "scroll"
        if feed_count == 0:
            log("No result feed found. This is likely where the scraper is blocked.")
            await page.screenshot(path=str(out_dir / "no_feed.png"), full_page=True)
            await context.close()
            await browser.close()
            summary_info.write_text(
                json.dumps(
                    {
                        "ok": False,
                        "stage": "no_feed",
                        "challenge_detected": challenge_hit,
                        "place_anchor_count": place_anchor_count,
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            return 3

        feed = page.locator('div[role="feed"]').first
        rolling_counts: list[int] = []
        for i in range(max_scrolls):
            await feed.evaluate("node => node.scrollBy(0, node.scrollHeight)")
            await page.wait_for_timeout(1200)
            count_now = await page.locator('a[href*="/maps/place/"]').count()
            rolling_counts.append(count_now)
            log(f"Scroll {i + 1}/{max_scrolls} -> anchors={count_now}")

            if i in {0, 4, max_scrolls - 1}:
                await page.screenshot(path=str(out_dir / f"scroll_{i + 1}.png"), full_page=True)

            html_low = (await page.content()).lower()
            if "vous avez atteint la fin de la liste" in html_low or "you have reached the end of the list" in html_low:
                log("Reached end-of-list marker.")
                break

        final_count = await page.locator('a[href*="/maps/place/"]').count()
        unique_urls = set()
        anchors = page.locator('a[href*="/maps/place/"]')
        for idx in range(min(final_count, 300)):
            href = await anchors.nth(idx).get_attribute("href")
            if href:
                unique_urls.add(href)

        await page.screenshot(path=str(out_dir / "final.png"), full_page=True)

        summary = {
            "ok": True,
            "query": query,
            "challenge_detected": challenge_hit,
            "anchors_detected": final_count,
            "unique_urls_sampled": len(unique_urls),
            "rolling_counts": rolling_counts,
            "url": page.url,
        }
        summary_info.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

        log(f"Final anchors: {final_count}")
        log(f"Unique sampled place URLs: {len(unique_urls)}")

        await context.close()
        await browser.close()
        return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Diagnose Google Maps Casablanca scraping flow")
    parser.add_argument("--query", default="cabinet kinesitherapie Casablanca")
    parser.add_argument("--lat", type=float, default=33.5731)
    parser.add_argument("--lng", type=float, default=-7.5898)
    parser.add_argument("--headed", action="store_true", help="Open browser window for visual debugging")
    parser.add_argument("--max-scrolls", type=int, default=15)
    parser.add_argument("--out-dir", default="debug_artifacts/casablanca")
    args = parser.parse_args()

    code = asyncio.run(
        run(
            query=args.query,
            lat=args.lat,
            lng=args.lng,
            headed=args.headed,
            max_scrolls=args.max_scrolls,
            out_dir=Path(args.out_dir),
        )
    )
    raise SystemExit(code)


if __name__ == "__main__":
    main()
