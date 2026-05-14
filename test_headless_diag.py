"""Headless diagnostic: test search + extraction."""
import asyncio
import sys
sys.path.insert(0, ".")

from scraper.gmaps_scraper import GMapsScraper


async def main():
    async with GMapsScraper(headless=True, min_delay_seconds=2, max_delay_seconds=3) as scraper:
        print("[1] Searching for place URLs...")
        urls = await scraper.search_and_collect_place_urls(
            query="cabinet kinesitherapie Casablanca",
            lat=33.5731,
            lng=-7.5898,
            max_scrolls=3,
            max_results=3,
        )
        print(f"    Found {len(urls)} URLs")
        if not urls:
            print("ERROR: No URLs found - search is broken")
            return
        for i, u in enumerate(urls[:3]):
            print(f"    [{i}] {u[:100]}")

        print("[2] Extracting first place...")
        try:
            result = await scraper.extract_place_details(urls[0], source_query="test", max_reviews=3)
            print(f"    nom_cabinet:  {result.get('nom_cabinet')}")
            print(f"    note_google:  {result.get('note_google')}")
            print(f"    nb_avis:      {result.get('nb_avis')}")
            print(f"    telephone:    {result.get('telephone')}")
            print(f"    adresse:      {result.get('adresse')}")
            print(f"    latitude:     {result.get('latitude')}")
            print(f"    longitude:    {result.get('longitude')}")
            print(f"    has_photo:    {result.get('has_photo')}")
            print(f"    categorie:    {result.get('categorie')}")
            reviews = result.get("reviews") or []
            print(f"    reviews:      {len(reviews)}")
            if reviews:
                print(f"    first review: {reviews[0].get('author')} - {str(reviews[0].get('text', ''))[:60]}")
        except Exception as e:
            print(f"    ERROR during extraction: {e}")
            import traceback
            traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
