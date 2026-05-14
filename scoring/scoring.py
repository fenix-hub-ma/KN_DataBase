from __future__ import annotations

from typing import Any

from rapidfuzz import fuzz

from scoring.therapist_estimator import estimate_therapists


TECHNIQUES = [
    "Mulligan",
    "Maitland",
    "Mobilisation specifique",
    "Cupping",
    "Ventouses",
    "Dry Needling",
    "Puncture seche",
    "Technique myotensive",
    "Correction posturale",
    "Etirements",
    "Tecar",
    "Scraping",
    "Crochetage",
    "Ondes de choc",
    "Tissus profonds",
    "Renforcement musculaire",
]


def _to_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _to_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def detect_segment_taille(name: str, nb_avis: int) -> str:
    low = (name or "").lower()
    if nb_avis > 200:
        return "Clinique"
    if "clinique" in low or "centre" in low or "pole" in low:
        return "Clinique"
    if nb_avis > 50:
        return "Cabinet groupe"
    return "Solo"


def detect_type_etablissement(lead: dict[str, Any]) -> str:
    category = str(lead.get("category") or "").lower()
    name = str(lead.get("nom_cabinet") or "").lower()
    source_query = str(lead.get("source_query") or "").lower()

    if "centre d'amincissement" in category or "centre amincissement" in source_query:
        return "Centre amincissement"
    if any(token in name for token in ["clinique", "centre de reeducation", "pole"]):
        return "Clinique reeducation"
    if any(token in name for token in ["centre", "complexe"]):
        return "Centre kine"
    return "Cabinet kine"


def detect_techniques(text: str, threshold: int = 85) -> list[str]:
    out: list[str] = []
    low = (text or "").lower()
    for tech in TECHNIQUES:
        score = fuzz.partial_ratio(tech.lower(), low)
        if score >= threshold:
            out.append(tech)
    return out


def compute_score_digital(lead: dict[str, Any]) -> float:
    has_website = 1.0 if lead.get("has_website") else 0.0
    nb_avis = _to_float(lead.get("nb_avis"))
    note_google = _to_float(lead.get("note_google"))
    has_photo = 1.0 if lead.get("has_photo") else 0.0
    has_social = 1.0 if (lead.get("instagram") or lead.get("facebook")) else 0.0

    score = (
        has_website * 3.0
        + min(nb_avis / 20.0, 3.0)
        + note_google * 0.4
        + has_photo * 0.6
        + has_social * 1.0
    )
    return round(max(0.0, min(score, 10.0)), 1)


def compute_fit_kinesuite(lead: dict[str, Any]) -> float:
    nb_therapeutes = _to_int(lead.get("nb_therapeutes_estime"))
    type_etab = str(lead.get("type_etablissement") or "").lower()
    nb_tech = _to_int(lead.get("nb_techniques_detectees"))

    score = 0.0
    score += 2.5 if nb_therapeutes >= 2 else 0.0
    score += 1.5 if ("amincissement" in type_etab or "clinique" in type_etab) else 0.0
    score += min(nb_tech / 2.0, 2.0)
    score += 1.0 if lead.get("owner_replies_reviews") else 0.0
    score += 1.0 if not lead.get("has_online_booking") else 0.0
    score += 1.0 if not lead.get("competitor_detected") else 0.0
    score += 1.0 if str(lead.get("statut_ouverture") or "").lower().startswith("ouvert") else 0.0

    return round(max(0.0, min(score, 10.0)), 1)


def compute_plan_cible(lead: dict[str, Any]) -> str:
    nb_therapeutes = _to_int(lead.get("nb_therapeutes_estime"))
    etab_type = str(lead.get("type_etablissement") or "").lower()
    nb_avis = _to_int(lead.get("nb_avis"))

    if nb_therapeutes >= 5 or "clinique" in etab_type or nb_avis > 200:
        return "Agent"
    return "Gold"


def compute_revenu_mensuel_estime(lead: dict[str, Any]) -> int:
    nb_avis = _to_float(lead.get("nb_avis"))
    return int(nb_avis * 0.3 * 200)


def compute_priorite(lead: dict[str, Any]) -> str:
    fit = _to_float(lead.get("fit_kinesuite"))
    ouvert = str(lead.get("statut_ouverture") or "").lower().startswith("ouvert")
    competitor = bool(lead.get("competitor_detected"))

    if fit >= 7 and ouvert and not competitor:
        return "Haute"
    if fit >= 4 and ouvert:
        return "Moyenne"
    return "Faible"


def score_lead(lead: dict[str, Any]) -> dict[str, Any]:
    estimated_therapists, confidence = estimate_therapists(lead)
    lead["nb_therapeutes_estime"] = estimated_therapists
    lead["therapist_confidence"] = confidence

    blob = " ".join(
        [
            str(lead.get("nom_cabinet") or ""),
            str(lead.get("nb_therapeutes_brut") or ""),
            str(lead.get("description") or ""),
            str(lead.get("site_text") or ""),
        ]
    )
    techniques = detect_techniques(blob)
    lead["mentions_techniques_kine"] = ", ".join(techniques)
    lead["nb_techniques_detectees"] = len(techniques)

    lead["type_etablissement"] = detect_type_etablissement(lead)
    lead["segment_taille"] = detect_segment_taille(
        str(lead.get("nom_cabinet") or ""),
        _to_int(lead.get("nb_avis")),
    )

    lead["score_digital"] = compute_score_digital(lead)
    lead["fit_kinesuite"] = compute_fit_kinesuite(lead)
    lead["plan_cible"] = compute_plan_cible(lead)
    lead["revenu_mensuel_estime"] = compute_revenu_mensuel_estime(lead)
    lead["priorite"] = compute_priorite(lead)

    return lead


def score_leads(leads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [score_lead(lead) for lead in leads]
