"""Test extract_place_details on a place we KNOW has a rating (Cabinet Fassi Fihri = 5.0, 18 avis)."""
import asyncio
import sys
sys.path.insert(0, ".")

from scraper.gmaps_scraper import GMapsScraper


async def main():
    # This URL is for Cabinet Fassi Fihri which we know has 5.0 rating and 18 reviews
    place_url = "https://www.google.com/maps/place/Cabinet+Fassi+Fihri+de+Kin%C3%A9sith%C3%A9rapie/@33.5856189,-7.6331509,17z"
    
    print("Testing extract_place_details on known-rated place...")
    print(f"URL: {place_url[:80]}")
    
    async with GMapsScraper(headless=False, min_delay_seconds=2, max_delay_seconds=3) as scraper:
        result = await scraper.extract_place_details(place_url, source_query="test", max_reviews=5)
        
        print(f"\n  nom_cabinet:   {result.get('nom_cabinet')}")
        print(f"  note_google:   {result.get('note_google')}")
        print(f"  nb_avis:       {result.get('nb_avis')}")
        print(f"  telephone:     {result.get('telephone')}")
        print(f"  reviews:       {len(result.get('reviews') or [])} reviews")
        
        if result.get('note_google') is None:
            print("\n  ** STILL FAILING - adding manual debug... **")
            # Create a new context manually and check what the page shows
            ctx = await scraper._new_context()
            page = await ctx.new_page()
            await page.goto(place_url, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(5)
            
            # Check for consent dialog
            consent = page.locator('button:has-text("Accepter"), button:has-text("Accept"), button:has-text("Tout accepter"), form[action*="consent"] button')
            consent_count = await consent.count()
            print(f"\n  Consent buttons found: {consent_count}")
            if consent_count > 0:
                txt = await consent.first.inner_text()
                print(f"  Consent button text: '{txt}'")
                await consent.first.click()
                await asyncio.sleep(3)
                print("  >> Clicked consent, checking again...")
                
            # Check selectors
            for sel, mode in [
                ("div.fontDisplayLarge", "text"),
                ("span.fontDisplayLarge", "text"),
                ('div[role="img"][aria-label*="toile"]', "attr"),
                ('span[aria-label*="avis"]', "attr"),
                ('button[jsaction*="reviewChart"]', "text"),
            ]:
                el = page.locator(sel).first
                if await el.count() > 0:
                    val = await (el.inner_text() if mode == "text" else el.get_attribute("aria-label"))
                    print(f"  {sel:50s} = '{val}'")
                else:
                    print(f"  {sel:50s} = NOT FOUND")
            
            await ctx.close()


if __name__ == "__main__":
    asyncio.run(main())
