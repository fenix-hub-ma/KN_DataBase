"""SQLite database for persistent lead storage with real-time inserts."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "leads.db"
_local = threading.local()


def _get_conn() -> sqlite3.Connection:
    """Get a thread-local connection."""
    if not hasattr(_local, "conn") or _local.conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _local.conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")
        _local.conn.execute("PRAGMA busy_timeout=5000")
        _init_tables(_local.conn)
    return _local.conn


def _init_tables(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS extractions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            status TEXT DEFAULT 'running',
            regions TEXT,
            cities TEXT,
            query TEXT,
            total_leads INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            extraction_id INTEGER NOT NULL,
            place_id TEXT,
            nom_cabinet TEXT,
            adresse TEXT,
            ville TEXT,
            region TEXT,
            latitude REAL,
            longitude REAL,
            url_gmaps TEXT,
            telephone TEXT,
            site_web TEXT,
            note_google REAL,
            nb_avis INTEGER,
            horaires TEXT,
            has_photo INTEGER DEFAULT 0,
            statut_ouverture TEXT,
            has_online_booking INTEGER DEFAULT 0,
            owner_replies_reviews INTEGER DEFAULT 0,
            nb_therapeutes_brut TEXT,
            categorie TEXT,
            date_ajout_gmaps TEXT,
            a_propos TEXT,
            phone_services TEXT,
            source_query TEXT,
            date_scraping TEXT,
            reviews TEXT,
            photo_urls TEXT,
            is_duplicate INTEGER DEFAULT 0,
            duplicate_of INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY (extraction_id) REFERENCES extractions(id)
        );

        CREATE INDEX IF NOT EXISTS idx_leads_place_id ON leads(place_id);
        CREATE INDEX IF NOT EXISTS idx_leads_telephone ON leads(telephone);
        CREATE INDEX IF NOT EXISTS idx_leads_extraction ON leads(extraction_id);
        CREATE INDEX IF NOT EXISTS idx_leads_duplicate ON leads(is_duplicate);
    """)


def create_extraction(name: str, regions: list[str], cities: list[str], query: str | None = None) -> int:
    """Create a new extraction session, return its ID."""
    conn = _get_conn()
    cur = conn.execute(
        "INSERT INTO extractions (name, started_at, regions, cities, query) VALUES (?, ?, ?, ?, ?)",
        (
            name,
            datetime.now(timezone.utc).isoformat(),
            json.dumps(regions, ensure_ascii=False),
            json.dumps(cities, ensure_ascii=False),
            query or "",
        ),
    )
    conn.commit()
    return cur.lastrowid


def finish_extraction(extraction_id: int, status: str = "completed") -> None:
    """Mark an extraction as finished."""
    conn = _get_conn()
    total = conn.execute("SELECT COUNT(*) FROM leads WHERE extraction_id = ?", (extraction_id,)).fetchone()[0]
    conn.execute(
        "UPDATE extractions SET finished_at = ?, status = ?, total_leads = ? WHERE id = ?",
        (datetime.now(timezone.utc).isoformat(), status, total, extraction_id),
    )
    conn.commit()


def insert_lead(extraction_id: int, lead: dict[str, Any]) -> int:
    """Insert a single lead in real-time. Returns the lead row ID."""
    conn = _get_conn()
    cur = conn.execute(
        """INSERT INTO leads (
            extraction_id, place_id, nom_cabinet, adresse, ville, region,
            latitude, longitude, url_gmaps, telephone, site_web,
            note_google, nb_avis, horaires, has_photo, statut_ouverture,
            has_online_booking, owner_replies_reviews, nb_therapeutes_brut,
            categorie, date_ajout_gmaps, a_propos, phone_services,
            source_query, date_scraping, reviews, photo_urls, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            extraction_id,
            lead.get("place_id", ""),
            lead.get("nom_cabinet", ""),
            lead.get("adresse", ""),
            lead.get("ville", ""),
            lead.get("region", ""),
            lead.get("latitude"),
            lead.get("longitude"),
            lead.get("url_gmaps", ""),
            lead.get("telephone", ""),
            lead.get("site_web", ""),
            lead.get("note_google"),
            lead.get("nb_avis"),
            lead.get("horaires", ""),
            1 if lead.get("has_photo") else 0,
            lead.get("statut_ouverture", ""),
            1 if lead.get("has_online_booking") else 0,
            1 if lead.get("owner_replies_reviews") else 0,
            lead.get("nb_therapeutes_brut", ""),
            lead.get("categorie", ""),
            lead.get("date_ajout_gmaps", ""),
            json.dumps(lead.get("a_propos") or {}, ensure_ascii=False),
            json.dumps(lead.get("phone_services") or {}, ensure_ascii=False),
            lead.get("source_query", ""),
            lead.get("date_scraping", ""),
            json.dumps(lead.get("reviews") or [], ensure_ascii=False),
            json.dumps(lead.get("photo_urls") or [], ensure_ascii=False),
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    conn.commit()
    return cur.lastrowid


def check_duplicate(lead: dict[str, Any]) -> int | None:
    """Check if a lead is a duplicate. Returns existing lead ID or None."""
    conn = _get_conn()
    # Strong signal: same place_id
    place_id = lead.get("place_id", "").strip()
    if place_id:
        row = conn.execute("SELECT id FROM leads WHERE place_id = ? AND is_duplicate = 0", (place_id,)).fetchone()
        if row:
            return row[0]
    # Strong signal: same phone number
    phone = lead.get("telephone", "").strip()
    if phone and len(phone) >= 8:
        row = conn.execute("SELECT id FROM leads WHERE telephone = ? AND is_duplicate = 0", (phone,)).fetchone()
        if row:
            return row[0]
    return None


def mark_duplicate(lead_id: int, duplicate_of: int) -> None:
    """Mark a lead as duplicate of another."""
    conn = _get_conn()
    conn.execute("UPDATE leads SET is_duplicate = 1, duplicate_of = ? WHERE id = ?", (duplicate_of, lead_id))
    conn.commit()


def unmark_duplicate(lead_id: int) -> None:
    """Unmark a lead as duplicate."""
    conn = _get_conn()
    conn.execute("UPDATE leads SET is_duplicate = 0, duplicate_of = NULL WHERE id = ?", (lead_id,))
    conn.commit()


def delete_lead(lead_id: int) -> None:
    """Delete a lead by ID."""
    conn = _get_conn()
    conn.execute("DELETE FROM leads WHERE id = ?", (lead_id,))
    conn.commit()


def delete_extraction(extraction_id: int) -> None:
    """Delete an extraction and all its leads."""
    conn = _get_conn()
    conn.execute("DELETE FROM leads WHERE extraction_id = ?", (extraction_id,))
    conn.execute("DELETE FROM extractions WHERE id = ?", (extraction_id,))
    conn.commit()


def get_extractions() -> list[dict[str, Any]]:
    """Get all extractions ordered by most recent."""
    conn = _get_conn()
    rows = conn.execute("SELECT * FROM extractions ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def get_extraction(extraction_id: int) -> dict[str, Any] | None:
    conn = _get_conn()
    row = conn.execute("SELECT * FROM extractions WHERE id = ?", (extraction_id,)).fetchone()
    return dict(row) if row else None


def get_leads(extraction_id: int | None = None, include_duplicates: bool = False, page: int = 1, per_page: int = 50) -> tuple[list[dict[str, Any]], int]:
    """Get leads with pagination. Returns (leads, total_count)."""
    conn = _get_conn()
    where_clauses = []
    params: list[Any] = []

    if extraction_id is not None:
        where_clauses.append("extraction_id = ?")
        params.append(extraction_id)
    if not include_duplicates:
        where_clauses.append("is_duplicate = 0")

    where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    total = conn.execute(f"SELECT COUNT(*) FROM leads{where_sql}", params).fetchone()[0]

    offset = (page - 1) * per_page
    rows = conn.execute(
        f"SELECT * FROM leads{where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [per_page, offset],
    ).fetchall()

    leads = []
    for r in rows:
        d = dict(r)
        d["reviews"] = json.loads(d["reviews"]) if d["reviews"] else []
        d["photo_urls"] = json.loads(d["photo_urls"]) if d["photo_urls"] else []
        d["a_propos"] = json.loads(d["a_propos"]) if d.get("a_propos") else {}
        d["phone_services"] = json.loads(d["phone_services"]) if d.get("phone_services") else {}
        leads.append(d)

    return leads, total


def get_duplicates() -> list[dict[str, Any]]:
    """Get all leads marked as duplicates."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT l.*, e.name as extraction_name FROM leads l LEFT JOIN extractions e ON l.extraction_id = e.id WHERE l.is_duplicate = 1 ORDER BY l.id DESC"
    ).fetchall()
    leads = []
    for r in rows:
        d = dict(r)
        d["reviews"] = json.loads(d["reviews"]) if d["reviews"] else []
        d["photo_urls"] = json.loads(d["photo_urls"]) if d["photo_urls"] else []
        d["a_propos"] = json.loads(d["a_propos"]) if d.get("a_propos") else {}
        d["phone_services"] = json.loads(d["phone_services"]) if d.get("phone_services") else {}
        leads.append(d)
    return leads


def get_stats() -> dict[str, Any]:
    """Get database statistics."""
    conn = _get_conn()
    total_leads = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
    unique_leads = conn.execute("SELECT COUNT(*) FROM leads WHERE is_duplicate = 0").fetchone()[0]
    duplicates = conn.execute("SELECT COUNT(*) FROM leads WHERE is_duplicate = 1").fetchone()[0]
    total_extractions = conn.execute("SELECT COUNT(*) FROM extractions").fetchone()[0]
    with_reviews = conn.execute("SELECT COUNT(*) FROM leads WHERE reviews != '[]' AND reviews IS NOT NULL").fetchone()[0]
    with_phone = conn.execute("SELECT COUNT(*) FROM leads WHERE telephone != '' AND telephone IS NOT NULL").fetchone()[0]
    with_website = conn.execute("SELECT COUNT(*) FROM leads WHERE site_web != '' AND site_web IS NOT NULL").fetchone()[0]
    return {
        "total_leads": total_leads,
        "unique_leads": unique_leads,
        "duplicates": duplicates,
        "total_extractions": total_extractions,
        "with_reviews": with_reviews,
        "with_phone": with_phone,
        "with_website": with_website,
    }


def search_leads(query: str, page: int = 1, per_page: int = 50) -> tuple[list[dict[str, Any]], int]:
    """Search leads by name, phone, address, or city."""
    conn = _get_conn()
    like = f"%{query}%"
    where = "WHERE is_duplicate = 0 AND (nom_cabinet LIKE ? OR telephone LIKE ? OR adresse LIKE ? OR ville LIKE ?)"
    params = [like, like, like, like]

    total = conn.execute(f"SELECT COUNT(*) FROM leads {where}", params).fetchone()[0]
    offset = (page - 1) * per_page
    rows = conn.execute(
        f"SELECT * FROM leads {where} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [per_page, offset],
    ).fetchall()

    leads = []
    for r in rows:
        d = dict(r)
        d["reviews"] = json.loads(d["reviews"]) if d["reviews"] else []
        d["photo_urls"] = json.loads(d["photo_urls"]) if d["photo_urls"] else []
        d["a_propos"] = json.loads(d["a_propos"]) if d.get("a_propos") else {}
        d["phone_services"] = json.loads(d["phone_services"]) if d.get("phone_services") else {}
        leads.append(d)

    return leads, total


def update_phone_services(lead_id: int, phone_services: dict[str, bool]) -> None:
    """Update the phone_services JSON field for a specific lead."""
    conn = _get_conn()
    conn.execute(
        "UPDATE leads SET phone_services = ? WHERE id = ?",
        (json.dumps(phone_services, ensure_ascii=False), lead_id),
    )
    conn.commit()


def get_lead_by_id(lead_id: int) -> dict[str, Any] | None:
    """Get a single lead by ID."""
    conn = _get_conn()
    row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["reviews"] = json.loads(d["reviews"]) if d["reviews"] else []
    d["photo_urls"] = json.loads(d["photo_urls"]) if d["photo_urls"] else []
    d["a_propos"] = json.loads(d["a_propos"]) if d.get("a_propos") else {}
    d["phone_services"] = json.loads(d["phone_services"]) if d.get("phone_services") else {}
    return d
