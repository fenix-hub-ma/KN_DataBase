from __future__ import annotations

import asyncio
import json
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

from flask import Flask, Response, jsonify, render_template, request, send_file

from db.database import (
    check_duplicate,
    create_extraction,
    delete_extraction,
    delete_lead,
    finish_extraction,
    get_duplicates,
    get_extraction,
    get_extractions,
    get_leads,
    get_stats,
    insert_lead,
    mark_duplicate,
    search_leads,
    unmark_duplicate,
    update_phone_services,
    get_lead_by_id,
)
from enrichment.web_enricher import enrich_leads
from enrichment.phone_checker import check_phones_batch, check_phone_services
from export.excel_exporter import export_leads_excel
from scoring.scoring import score_leads
from scraper.pipeline import load_regions, run_scrape


ROOT_DIR = Path(__file__).resolve().parents[1]
SCRAPE_THREAD: threading.Thread | None = None
STOP_EVENT = threading.Event()
LAST_EXPORT_PATH: Path | None = None
IS_RUNNING = False
CURRENT_EXTRACTION_ID: int | None = None

app = Flask(__name__, template_folder=str(ROOT_DIR / "ui" / "templates"))


class EventBus:
    """Broadcasts progress events to every SSE client without consuming messages."""

    def __init__(self, max_events: int = 3000) -> None:
        self._events: deque[tuple[int, dict[str, Any]]] = deque(maxlen=max_events)
        self._next_id = 1
        self._condition = threading.Condition()

    def publish(self, event: dict[str, Any]) -> int:
        with self._condition:
            event_id = self._next_id
            self._next_id += 1
            payload = dict(event)
            payload["event_id"] = event_id
            payload["ts"] = int(time.time())
            self._events.append((event_id, payload))
            self._condition.notify_all()
            return event_id

    def since(self, last_id: int, timeout_seconds: int = 20) -> list[dict[str, Any]]:
        with self._condition:
            if not any(event_id > last_id for event_id, _ in self._events):
                self._condition.wait(timeout=timeout_seconds)
            return [payload for event_id, payload in self._events if event_id > last_id]


EVENT_BUS = EventBus()

LIVE_LEADS_FILE = ROOT_DIR / "output" / "leads_live.jsonl"


def emit(event: dict[str, Any]) -> None:
    # Incremental save: append each lead to a JSONL file as it arrives
    if event.get("type") == "lead_detail" and event.get("lead"):
        lead_data = event["lead"]
        LIVE_LEADS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LIVE_LEADS_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(lead_data, ensure_ascii=False) + "\n")
        # Save to SQLite in real-time
        if CURRENT_EXTRACTION_ID is not None:
            dup_of = check_duplicate(lead_data)
            lead_row_id = insert_lead(CURRENT_EXTRACTION_ID, lead_data)
            if dup_of:
                mark_duplicate(lead_row_id, dup_of)
            # Set the DB id on the lead BEFORE publishing so clients receive it
            lead_data["id"] = lead_row_id
            event["lead"] = lead_data
    EVENT_BUS.publish(event)


def _run_worker(selected_regions: set[str], selected_cities: set[str], custom_query: str | None,
                headless: bool = True, test_mode: bool = False, max_reviews: int = 10,
                test_max_leads: int = 10, max_results_per_query: int = 20,
                delay_min: float = 1.5, delay_max: float = 4.0, page_timeout: int = 30,
                check_phone: bool = False, phone_services: list[str] | None = None) -> None:
    global LAST_EXPORT_PATH, IS_RUNNING, CURRENT_EXTRACTION_ID
    IS_RUNNING = True
    STOP_EVENT.clear()
    # Clear the incremental leads file for a fresh run
    if LIVE_LEADS_FILE.exists():
        LIVE_LEADS_FILE.unlink()

    # Create extraction record in DB
    city_list = sorted(selected_cities)
    region_list = sorted(selected_regions)
    ext_name = f"{'Test - ' if test_mode else ''}{', '.join(city_list[:3])}{'...' if len(city_list) > 3 else ''}"
    CURRENT_EXTRACTION_ID = create_extraction(
        name=ext_name,
        regions=region_list,
        cities=city_list,
        query=custom_query,
    )

    emit(
        {
            "type": "worker_started",
            "regions": len(selected_regions),
            "cities": len(selected_cities),
            "custom_query": bool(custom_query),
            "headless": headless,
            "test_mode": test_mode,
        }
    )
    emit({"type": "phase", "name": "scrape_starting" + (" (TEST)" if test_mode else "")})

    try:
        max_leads = test_max_leads if test_mode else None
        leads = asyncio.run(
            run_scrape(
                selected_regions=selected_regions,
                selected_cities=selected_cities,
                custom_query=custom_query,
                headless=headless,
                progress_callback=emit,
                should_stop=STOP_EVENT.is_set,
                max_leads=max_leads,
                max_reviews=max_reviews,
                max_results_per_query=max_results_per_query,
                delay_min=delay_min,
                delay_max=delay_max,
                page_timeout=page_timeout,
            )
        )

        # Phone services check (WhatsApp, Telegram, etc.)
        if check_phone:
            emit({"type": "phase", "name": "phone_check"})
            leads = asyncio.run(
                check_phones_batch(
                    leads,
                    services=phone_services,
                    delay_between=delay_min,
                    progress_callback=emit,
                )
            )

        emit({"type": "phase", "name": "enrichment"})
        leads = asyncio.run(enrich_leads(leads))

        emit({"type": "phase", "name": "scoring"})
        leads = score_leads(leads)

        LAST_EXPORT_PATH = export_leads_excel(leads, output_dir=ROOT_DIR / "output")
        finish_extraction(CURRENT_EXTRACTION_ID, status="completed")
        emit({"type": "export_ready", "path": str(LAST_EXPORT_PATH), "leads": len(leads)})
    except Exception as exc:
        if CURRENT_EXTRACTION_ID:
            finish_extraction(CURRENT_EXTRACTION_ID, status="error")
        emit({"type": "error", "message": str(exc)})
    finally:
        IS_RUNNING = False
        CURRENT_EXTRACTION_ID = None
        emit({"type": "idle"})


@app.get("/")
def index():
    cfg = load_regions(ROOT_DIR / "config" / "regions.json")
    return render_template("index_v2.html", config=cfg)


@app.post("/start")
def start_scrape():
    global SCRAPE_THREAD, IS_RUNNING
    # Auto-clear stale flag if the thread died
    if IS_RUNNING and SCRAPE_THREAD is not None and not SCRAPE_THREAD.is_alive():
        IS_RUNNING = False
    if IS_RUNNING:
        return jsonify({"ok": False, "error": "Scrape already running"}), 409

    payload = request.get_json(silent=True) or {}
    selected_regions = set(payload.get("regions", []))
    selected_cities = set(payload.get("cities", []))
    custom_query = payload.get("custom_query") or None
    headless = payload.get("headless", True)
    test_mode = payload.get("test_mode", False)
    test_max_leads = int(payload.get("test_max_leads", 10))
    max_reviews = int(payload.get("max_reviews", 10))
    max_results_per_query = int(payload.get("max_results_per_query", 20))
    delay_min = float(payload.get("delay_min", 1.5))
    delay_max = float(payload.get("delay_max", 4.0))
    page_timeout = int(payload.get("page_timeout", 30))
    check_phone = payload.get("check_phone", False)
    phone_services = payload.get("phone_services") or ["whatsapp", "telegram"]

    SCRAPE_THREAD = threading.Thread(
        target=_run_worker,
        args=(selected_regions, selected_cities, custom_query, headless, test_mode, max_reviews,
              test_max_leads, max_results_per_query, delay_min, delay_max, page_timeout,
              check_phone, phone_services),
        daemon=True,
    )
    SCRAPE_THREAD.start()
    emit(
        {
            "type": "start_ack",
            "regions": len(selected_regions),
            "cities": len(selected_cities),
            "custom_query": bool(custom_query),
        }
    )
    return jsonify({"ok": True})


@app.post("/stop")
def stop_scrape():
    STOP_EVENT.set()
    emit({"type": "stopping"})
    return jsonify({"ok": True})


@app.post("/reset")
def reset_state():
    global IS_RUNNING, SCRAPE_THREAD
    STOP_EVENT.set()
    IS_RUNNING = False
    SCRAPE_THREAD = None
    emit({"type": "reset"})
    return jsonify({"ok": True})


@app.get("/stream")
def stream():
    try:
        initial_last_id = int(request.args.get("last_id", "0"))
    except ValueError:
        initial_last_id = 0

    def generate():
        last_id = initial_last_id

        while True:
            batch = EVENT_BUS.since(last_id=last_id, timeout_seconds=20)
            if batch:
                for event in batch:
                    last_id = int(event.get("event_id", last_id))
                    yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
            else:
                # Heartbeat keeps connection alive behind proxies.
                heartbeat = {"type": "ping", "ts": int(time.time())}
                yield "data: " + json.dumps(heartbeat, ensure_ascii=False) + "\n\n"

    response = Response(generate(), mimetype="text/event-stream")
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Connection"] = "keep-alive"
    response.headers["X-Accel-Buffering"] = "no"
    return response


@app.get("/export")
def export_file():
    if not LAST_EXPORT_PATH or not LAST_EXPORT_PATH.exists():
        return jsonify({"ok": False, "error": "No export available yet"}), 404
    return send_file(LAST_EXPORT_PATH, as_attachment=True)


# ---- Extractions Management Page & API ----

@app.get("/extractions")
def extractions_page():
    return render_template("extractions.html")


@app.get("/lead/<int:lead_id>")
def lead_detail_page(lead_id: int):
    return render_template("lead_detail.html", lead_id=lead_id)


@app.get("/api/leads/<int:lead_id>")
def api_get_lead(lead_id: int):
    lead = get_lead_by_id(lead_id)
    if not lead:
        return jsonify({"ok": False, "error": "Not found"}), 404
    return jsonify({"ok": True, "lead": lead})


@app.get("/api/extractions")
def api_extractions():
    return jsonify({"ok": True, "extractions": get_extractions()})


@app.get("/api/extractions/<int:ext_id>")
def api_extraction_detail(ext_id: int):
    ext = get_extraction(ext_id)
    if not ext:
        return jsonify({"ok": False, "error": "Not found"}), 404
    return jsonify({"ok": True, "extraction": ext})


@app.delete("/api/extractions/<int:ext_id>")
def api_delete_extraction(ext_id: int):
    delete_extraction(ext_id)
    return jsonify({"ok": True})


@app.get("/api/leads")
def api_leads():
    ext_id = request.args.get("extraction_id", type=int)
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    include_dup = request.args.get("include_duplicates", "false").lower() == "true"
    leads, total = get_leads(extraction_id=ext_id, include_duplicates=include_dup, page=page, per_page=per_page)
    return jsonify({"ok": True, "leads": leads, "total": total, "page": page, "per_page": per_page})


@app.get("/api/leads/search")
def api_search_leads():
    q = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)
    if not q:
        return jsonify({"ok": False, "error": "Query required"}), 400
    leads, total = search_leads(q, page=page)
    return jsonify({"ok": True, "leads": leads, "total": total, "page": page})


@app.delete("/api/leads/<int:lead_id>")
def api_delete_lead(lead_id: int):
    delete_lead(lead_id)
    return jsonify({"ok": True})


@app.post("/api/leads/<int:lead_id>/mark_duplicate")
def api_mark_dup(lead_id: int):
    data = request.get_json(silent=True) or {}
    dup_of = data.get("duplicate_of")
    if not dup_of:
        return jsonify({"ok": False, "error": "duplicate_of required"}), 400
    mark_duplicate(lead_id, int(dup_of))
    return jsonify({"ok": True})


@app.post("/api/leads/<int:lead_id>/unmark_duplicate")
def api_unmark_dup(lead_id: int):
    unmark_duplicate(lead_id)
    return jsonify({"ok": True})


@app.post("/api/leads/<int:lead_id>/check_phone")
def api_check_phone(lead_id: int):
    """Check WhatsApp/Telegram/Viber for a lead's phone and save to DB."""
    import asyncio

    data = request.get_json(silent=True) or {}
    phone = data.get("phone", "").strip()
    services = data.get("services", ["whatsapp"])

    if not phone:
        return jsonify({"ok": False, "error": "No phone number"}), 400

    # Run async check
    results = asyncio.run(check_phone_services(phone, services))

    # Save to database
    update_phone_services(lead_id, results)

    return jsonify({"ok": True, "phone_services": results})


@app.get("/api/duplicates")
def api_duplicates():
    return jsonify({"ok": True, "duplicates": get_duplicates()})


@app.get("/api/stats")
def api_stats():
    return jsonify({"ok": True, "stats": get_stats()})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
