"""Quick test: scrape a single well-known kine cabinet in Casablanca and check reviews."""
import asyncio
import json
import sys
sys.path.insert(0, ".")

from scraper.gmaps_scraper import GMapsScraper


async def main():
    print("=" * 60)
    print("TEST: Extracting reviews from a Google Maps place")
    print("=" * 60)

    async with GMapsScraper(headless=False, min_delay_seconds=2, max_delay_seconds=4) as scraper:
        ctx = await scraper._browser.new_context(
            locale="fr-FR",
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        page = await ctx.new_page()

        # Search for a place that definitely has reviews
        search_url = "https://www.google.com/maps/search/cabinet+kinesitherapie+Casablanca"
        print(f"\n[1] Navigating to: {search_url}")
        await page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(4)

        # Accept cookies if prompted
        try:
            accept_btn = page.locator('button:has-text("Accepter"), button:has-text("Accept")')
            if await accept_btn.count() > 0:
                await accept_btn.first.click()
                await asyncio.sleep(1)
        except:
            pass

        # Find first result link
        links = page.locator('a[href*="/maps/place/"]')
        count = await links.count()
        print(f"[2] Found {count} place links")
        
        if count == 0:
            print("ERROR: No places found!")
            await ctx.close()
            return

        # Click first result
        first_link = links.first
        href = await first_link.get_attribute("href")
        print(f"[3] Opening first place: {href[:80]}...")
        await first_link.click()
        await asyncio.sleep(4)

        # Extract place name
        name_el = page.locator('h1').first
        name = await name_el.inner_text() if await name_el.count() > 0 else "Unknown"
        print(f"[4] Place: {name}")

        # Extract rating
        rating_el = page.locator('div.fontDisplayLarge, span.fontDisplayLarge').first
        rating = None
        if await rating_el.count() > 0:
            rating = await rating_el.inner_text()
        else:
            # Try aria-label
            img_el = page.locator('div[role="img"][aria-label*="toile"], div[role="img"][aria-label*="star"]').first
            if await img_el.count() > 0:
                rating = await img_el.get_attribute("aria-label")
        print(f"[5] Rating: {rating}")

        # Extract reviews count
        nb_avis = None
        for sel in ['button[jsaction*="review"]', 'span[aria-label*="avis"]', 'a[href*="reviews"]', 'button:has-text("avis")']:
            el = page.locator(sel).first
            if await el.count() > 0:
                txt = await el.inner_text()
                if txt:
                    nb_avis = txt
                    break
        print(f"[6] Reviews count text: {nb_avis}")

        # Now extract actual reviews
        print(f"\n[7] Extracting reviews...")
        reviews = await scraper._extract_reviews(page, max_reviews=5)
        
        print(f"\n{'=' * 60}")
        print(f"RESULT: Got {len(reviews)} reviews")
        print(f"{'=' * 60}")
        
        if reviews:
            for i, r in enumerate(reviews, 1):
                print(f"\n--- Review #{i} ---")
                print(f"  Author: {r.get('author', '-')}")
                print(f"  Rating: {r.get('rating', '-')}")
                print(f"  Date:   {r.get('date', '-')}")
                print(f"  Text:   {(r.get('text', '') or '')[:120]}...")
                if r.get('owner_reply'):
                    print(f"  Reply:  {r['owner_reply'][:80]}...")
        else:
            print("\n*** NO REVIEWS EXTRACTED ***")
            print("Taking screenshot for debugging...")
            await page.screenshot(path="output/debug_reviews.png")
            print("Saved: output/debug_reviews.png")
            # Print page content for debugging
            content = await page.content()
            if 'jftiEf' in content:
                print("  -> Found 'jftiEf' class in page (review containers exist)")
            if 'data-review-id' in content:
                print("  -> Found 'data-review-id' in page")
            if 'wiI7pd' in content:
                print("  -> Found 'wiI7pd' class (review text spans)")

        await ctx.close()
    
    print("\n[DONE]")


if __name__ == "__main__":
    asyncio.run(main())
