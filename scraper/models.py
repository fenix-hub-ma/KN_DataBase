from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(slots=True)
class Lead:
    nom_cabinet: str = ""
    adresse: str = ""
    ville: str = ""
    region: str = ""
    latitude: float | None = None
    longitude: float | None = None
    place_id: str = ""
    url_gmaps: str = ""
    telephone: str = ""
    site_web: str = ""
    note_google: float | None = None
    nb_avis: int | None = None
    horaires: str = ""
    has_photo: bool = False
    statut_ouverture: str = ""
    has_online_booking: bool = False
    owner_replies_reviews: bool = False
    nb_therapeutes_brut: str = ""
    source_query: str = ""
    date_scraping: str = ""
    # New: date added to Google Maps & About section
    categorie: str = ""
    date_ajout_gmaps: str = ""  # "Sur Google depuis..." or oldest review date
    a_propos: dict | None = None  # Full about section: services, accessibility, etc.
    # Reviews & Photos
    reviews: list | None = None  # list of dicts: {author, text, rating, date, owner_reply}
    photo_urls: list | None = None  # list of photo URL strings

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if not data["date_scraping"]:
            data["date_scraping"] = datetime.now(timezone.utc).isoformat()
        return data
