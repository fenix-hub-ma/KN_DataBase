from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any

from scraper.checkpoint import CheckpointStore
from scraper.dedupe import dedupe_by_place_id, dedupe_fuzzy, extract_place_id
from scraper.gmaps_scraper import GMapsScraper
from scraper.logging_config import setup_logger


logger = setup_logger()


def load_regions(path: str | Path = "config/regions.json") -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as fh:
        return json.load(fh)


async def run_scrape(
    selected_regions: set[str] | None = None,
    selected_cities: set[str] | None = None,
    custom_query: str | None = None,
    headless: bool = True,
    progress_callback=None,
    should_stop=None,
    max_leads: int | None = None,
    max_reviews: int = 10,
    max_results_per_query: int = 20,
    delay_min: float = 1.5,
    delay_max: float = 4.0,
    page_timeout: int = 30,
) -> list[dict[str, Any]]:
    cfg = load_regions()
    checkpoint = CheckpointStore("checkpoint.json")
    leads: list[dict[str, Any]] = []

    async def emit(event: dict[str, Any]) -> None:
        if not progress_callback:
            return
        result = progress_callback(event)
        if inspect.isawaitable(result):
            await result

    jobs: list[tuple[str, dict[str, Any], str]] = []
    for region_item in cfg["regions"]:
        region_name = region_item["region"]
        if selected_regions and region_name not in selected_regions:
            continue

        for city in region_item["cities"]:
            city_name = city["name"]
            if selected_cities and city_name not in selected_cities:
                continue

            templates = [custom_query] if custom_query else cfg["query_templates"]
            for template in templates:
                jobs.append((region_name, city, template))

    total_jobs = len(jobs)
    done_jobs = 0
    await emit({"type": "started", "total_jobs": total_jobs, "checkpoint_count": checkpoint.count})

    async with GMapsScraper(headless=headless, min_delay_seconds=delay_min, max_delay_seconds=delay_max, page_timeout=page_timeout) as scraper:
        for region_name, city, template in jobs:
            if should_stop and should_stop():
                await emit({"type": "stopped", "processed_jobs": done_jobs, "total_jobs": total_jobs})
                break
            if max_leads and len(leads) >= max_leads:
                await emit({"type": "stopped", "processed_jobs": done_jobs, "total_jobs": total_jobs})
                break

            city_name = city["name"]
            query = template.format(ville=city_name)
            await emit(
                {
                    "type": "job_started",
                    "region": region_name,
                    "city": city_name,
                    "query": query,
                    "done_jobs": done_jobs,
                    "total_jobs": total_jobs,
                    "leads": len(leads),
                }
            )

            logger.info(f"Search query: {query}")
            urls = await scraper.search_and_collect_place_urls(
                query=query,
                lat=city["lat"],
                lng=city["lng"],
                max_results=max_results_per_query,
                progress_callback=emit,
            )

            for url in urls:
                if should_stop and should_stop():
                    break
                if max_leads and len(leads) >= max_leads:
                    break

                place_id = extract_place_id(url)
                if place_id and checkpoint.has(place_id):
                    continue

                try:
                    lead = await scraper.extract_place_details(url, source_query=query, max_reviews=max_reviews)
                    lead["region"] = region_name
                    lead["ville"] = city_name
                    if place_id and not lead.get("place_id"):
                        lead["place_id"] = place_id

                    leads.append(lead)
                    if lead.get("place_id"):
                        checkpoint.add(str(lead["place_id"]))
                    await emit(
                        {
                            "type": "lead_detail",
                            "lead": {
                                "nom_cabinet": lead.get("nom_cabinet"),
                                "ville": lead.get("ville"),
                                "region": lead.get("region"),
                                "adresse": lead.get("adresse"),
                                "telephone": lead.get("telephone"),
                                "note_google": lead.get("note_google"),
                                "nb_avis": lead.get("nb_avis"),
                                "site_web": lead.get("site_web"),
                                "url_gmaps": lead.get("url_gmaps"),
                                "horaires": lead.get("horaires"),
                                "statut_ouverture": lead.get("statut_ouverture"),
                                "has_photo": lead.get("has_photo"),
                                "has_online_booking": lead.get("has_online_booking"),
                                "latitude": lead.get("latitude"),
                                "longitude": lead.get("longitude"),
                                "place_id": lead.get("place_id"),
                                "source_query": lead.get("source_query"),
                                "date_scraping": lead.get("date_scraping"),
                                "reviews": lead.get("reviews"),
                                "photo_urls": lead.get("photo_urls"),
                                "categorie": lead.get("categorie"),
                                "date_ajout_gmaps": lead.get("date_ajout_gmaps"),
                                "a_propos": lead.get("a_propos"),
                                "phone_services": lead.get("phone_services"),
                            },
                            "total": len(leads),
                            "region": region_name,
                            "city": city_name,
                        }
                    )
                except Exception as exc:
                    logger.warning(f"Skipping failed place: {url} | {exc}")

            checkpoint.save()
            done_jobs += 1
            await emit(
                {
                    "type": "job_done",
                    "region": region_name,
                    "city": city_name,
                    "query": query,
                    "done_jobs": done_jobs,
                    "total_jobs": total_jobs,
                    "leads": len(leads),
                }
            )

    logger.info("Deduplication by place_id")
    leads = dedupe_by_place_id(leads)
    logger.info("Fuzzy deduplication name+address")
    leads = dedupe_fuzzy(leads)
    checkpoint.save()
    await emit({"type": "finished", "leads": len(leads), "total_jobs": total_jobs})
    return leads
