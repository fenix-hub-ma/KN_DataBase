"""Diagnostic: check what selectors actually find on a place page."""
import asyncio
import sys
sys.path.insert(0, ".")

from playwright.async_api import async_playwright


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        ctx = await browser.new_context(locale="fr-FR", viewport={"width": 1280, "height": 900})
        page = await ctx.new_page()

        # First get a real place URL
        await page.goto("https://www.google.com/maps/search/cabinet+kinesitherapie+Casablanca", wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(4)
        
        try:
            accept = page.locator('button:has-text("Accepter"), button:has-text("Accept")')
            if await accept.count() > 0:
                await accept.first.click()
                await asyncio.sleep(1)
        except:
            pass

        links = page.locator('a[href*="/maps/place/"]')
        href = await links.first.get_attribute("href")
        print(f"Place URL: {href[:80]}")

        # Now navigate like the scraper does
        await page.goto(href, wait_until="domcontentloaded", timeout=30000)
        print("\n--- After domcontentloaded + 2s sleep ---")
        await asyncio.sleep(2)

        # Check what we find with various selectors
        selectors_to_test = [
            ("h1", "text"),
            ("div.fontDisplayLarge", "text"),
            ("span.fontDisplayLarge", "text"),
            ("div.fontDisplayLarge", "aria-label"),
            ("span.fontDisplayLarge", "aria-label"),
            ('div[role="img"][aria-label*="toile"]', "aria-label"),
            ('div[role="img"][aria-label*="star"]', "aria-label"),
            ('span.ceNzKf', "aria-label"),  # common rating container
            ('span[role="img"]', "aria-label"),
            ('button[jsaction*="review"]', "text"),
            ('button[jsaction*="reviewChart"]', "text"),
            ('span[aria-label*="avis"]', "text"),
            ('span[aria-label*="avis"]', "aria-label"),
            ('a[href*="reviews"]', "text"),
        ]

        for sel, mode in selectors_to_test:
            el = page.locator(sel).first
            count = await el.count()
            if count > 0:
                if mode == "text":
                    val = await el.inner_text()
                else:
                    val = await el.get_attribute(mode)
                print(f"  {sel:55s} [{mode:10s}] = '{val}'")
            else:
                print(f"  {sel:55s} [{mode:10s}] = NOT FOUND")

        # Wait more and try again
        print("\n--- After additional 5s wait ---")
        await asyncio.sleep(5)

        for sel, mode in selectors_to_test:
            el = page.locator(sel).first
            count = await el.count()
            if count > 0:
                if mode == "text":
                    val = await el.inner_text()
                else:
                    val = await el.get_attribute(mode)
                print(f"  {sel:55s} [{mode:10s}] = '{val}'")
            else:
                print(f"  {sel:55s} [{mode:10s}] = NOT FOUND")

        await ctx.close()
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
