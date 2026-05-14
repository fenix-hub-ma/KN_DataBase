"""Get a REAL URL from search results and test extraction on it."""
import asyncio
import sys
sys.path.insert(0, ".")

from scraper.gmaps_scraper import GMapsScraper


async def main():
    print("=" * 60)
    print("TEST: Full scraper flow - search then extract")
    print("=" * 60)

    async with GMapsScraper(headless=False, min_delay_seconds=2, max_delay_seconds=3) as scraper:
        # Step 1: Get real place URLs via the scraper's search function
        print("\n[1] Searching...")
        urls = await scraper.search_and_collect_place_urls(
            query="cabinet kinesitherapie Casablanca",
            lat=33.5731,
            lng=-7.5898,
            max_scrolls=3,
        )
        print(f"    Found {len(urls)} URLs")
        
        if not urls:
            print("ERROR: No URLs found")
            return

        # Show first 3 URLs
        for i, u in enumerate(urls[:3]):
            print(f"    [{i}] {u[:100]}")

        # Step 2: Extract details from the first place
        print(f"\n[2] Extracting place 1...")
        result = await scraper.extract_place_details(urls[0], source_query="test", max_reviews=3)
        
        print(f"    nom_cabinet:  {result.get('nom_cabinet')}")
        print(f"    note_google:  {result.get('note_google')}")
        print(f"    nb_avis:      {result.get('nb_avis')}")
        print(f"    telephone:    {result.get('telephone')}")
        print(f"    reviews:      {len(result.get('reviews') or [])}")

        # Step 3: Extract details from the second place
        if len(urls) > 1:
            print(f"\n[3] Extracting place 2...")
            result2 = await scraper.extract_place_details(urls[1], source_query="test", max_reviews=3)
            
            print(f"    nom_cabinet:  {result2.get('nom_cabinet')}")
            print(f"    note_google:  {result2.get('note_google')}")
            print(f"    nb_avis:      {result2.get('nb_avis')}")
            print(f"    telephone:    {result2.get('telephone')}")
            print(f"    reviews:      {len(result2.get('reviews') or [])}")

        # Step 4: Extract a third
        if len(urls) > 2:
            print(f"\n[4] Extracting place 3...")
            result3 = await scraper.extract_place_details(urls[2], source_query="test", max_reviews=3)
            
            print(f"    nom_cabinet:  {result3.get('nom_cabinet')}")
            print(f"    note_google:  {result3.get('note_google')}")
            print(f"    nb_avis:      {result3.get('nb_avis')}")
            print(f"    telephone:    {result3.get('telephone')}")
            print(f"    reviews:      {len(result3.get('reviews') or [])}")

    print("\n[DONE]")


if __name__ == "__main__":
    asyncio.run(main())
