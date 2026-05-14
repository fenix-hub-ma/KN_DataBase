"""Diagnostic: test extract_place_details on a known place URL."""
import asyncio
import sys
sys.path.insert(0, ".")

from scraper.gmaps_scraper import GMapsScraper


async def main():
    # Use a known place URL that has ratings
    place_url = "https://www.google.com/maps/place/Cabinet+Fassi+Fihri+de+Kin%C3%A9sith%C3%A9rapie/data=!4m2!3m1!1s0xda7cd5e37a4f2f5:0x8e1e6f6e4d7e5f0a"
    
    # Alternative: use a direct maps URL
    place_url = "https://www.google.com/maps/search/cabinet+kinesitherapie+Casablanca"
    
    print("=" * 60)
    print("DIAGNOSTIC: Testing extract_place_details flow")
    print("=" * 60)

    async with GMapsScraper(headless=False, min_delay_seconds=2, max_delay_seconds=3) as scraper:
        ctx = await scraper._browser.new_context(
            locale="fr-FR",
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        page = await ctx.new_page()

        # Step 1: Search to get a real place URL
        print("\n[1] Searching to get a place URL...")
        await page.goto("https://www.google.com/maps/search/cabinet+kinesitherapie+Casablanca", wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(4)
        
        # Accept cookies
        try:
            accept = page.locator('button:has-text("Accepter"), button:has-text("Accept")')
            if await accept.count() > 0:
                await accept.first.click()
                await asyncio.sleep(1)
        except:
            pass

        links = page.locator('a[href*="/maps/place/"]')
        count = await links.count()
        print(f"    Found {count} place links")
        if count == 0:
            print("ERROR: No links found")
            await ctx.close()
            return

        href = await links.first.get_attribute("href")
        print(f"    Using: {href[:80]}...")
        await ctx.close()

        # Step 2: Now use extract_place_details like the real scraper does
        print("\n[2] Calling extract_place_details (same as production)...")
        result = await scraper.extract_place_details(href, source_query="test", max_reviews=5)
        
        print("\n" + "=" * 60)
        print("RESULTS:")
        print("=" * 60)
        print(f"  nom_cabinet:   {result.get('nom_cabinet')}")
        print(f"  note_google:   {result.get('note_google')}")
        print(f"  nb_avis:       {result.get('nb_avis')}")
        print(f"  telephone:     {result.get('telephone')}")
        print(f"  adresse:       {result.get('adresse')}")
        print(f"  horaires:      {result.get('horaires', '')[:50]}")
        print(f"  has_photo:     {result.get('has_photo')}")
        print(f"  latitude:      {result.get('latitude')}")
        print(f"  longitude:     {result.get('longitude')}")
        
        reviews = result.get('reviews') or []
        print(f"  reviews:       {len(reviews)} reviews")
        if reviews:
            print(f"    First: {reviews[0].get('author')} - {reviews[0].get('text', '')[:60]}")
        
        photos = result.get('photo_urls') or []
        print(f"  photo_urls:    {len(photos)} photos")
        
        # Identify what's missing
        print("\n--- DIAGNOSIS ---")
        issues = []
        if result.get('note_google') is None:
            issues.append("note_google is None - rating selector not working")
        if result.get('nb_avis') is None:
            issues.append("nb_avis is None - reviews count selector not working")
        if not reviews:
            issues.append("reviews empty - review tab click or extraction failed")
        if not result.get('nom_cabinet'):
            issues.append("nom_cabinet empty - h1 not found (page may not have loaded)")
        
        if issues:
            print("ISSUES FOUND:")
            for i in issues:
                print(f"  - {i}")
        else:
            print("ALL OK - extraction working correctly!")


if __name__ == "__main__":
    asyncio.run(main())
