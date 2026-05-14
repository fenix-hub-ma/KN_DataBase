from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation


EXPORT_COLUMNS = [
    "nom_cabinet",
    "adresse",
    "ville",
    "region",
    "latitude",
    "longitude",
    "place_id",
    "url_gmaps",
    "telephone",
    "site_web",
    "email",
    "instagram",
    "facebook",
    "horaires",
    "note_google",
    "nb_avis",
    "has_photo",
    "statut_ouverture",
    "has_online_booking",
    "owner_replies_reviews",
    "nb_therapeutes_brut",
    "has_website",
    "has_patient_portal",
    "competitor_detected",
    "enrichment_status",
    "score_digital",
    "fit_kinesuite",
    "type_etablissement",
    "segment_taille",
    "nb_therapeutes_estime",
    "mentions_techniques_kine",
    "plan_cible",
    "priorite",
    "revenu_mensuel_estime",
    "date_scraping",
    "source_query",
    "reviews",
    "photo_urls",
    "categorie",
    "date_ajout_gmaps",
    "a_propos",
    "phone_services",
    "statut_prospect",
    "canal_contact",
    "nom_interlocuteur",
    "date_premier_contact",
    "date_dernier_contact",
    "commentaire",
]

GROUPS = {
    "A:H": "CFE2F3",
    "I:N": "FCE4D6",
    "O:U": "E2F0D9",
    "V:Y": "F4CCCC",
    "Z:AF": "FFF2CC",
    "AG:AJ": "D9EAD3",
    "AK:AP": "EAD1DC",
}


def _empty_df() -> pd.DataFrame:
    return pd.DataFrame(columns=EXPORT_COLUMNS)


def _build_stats(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    if df.empty:
        return {
            "region_priority": pd.DataFrame(),
            "type_plan": pd.DataFrame(),
            "fit_by_region": pd.DataFrame(),
            "totals": pd.DataFrame(),
            "coverage": pd.DataFrame(),
        }

    region_priority = pd.pivot_table(
        df,
        index="region",
        columns="priorite",
        values="nom_cabinet",
        aggfunc="count",
        fill_value=0,
    )

    type_plan = pd.pivot_table(
        df,
        index="type_etablissement",
        columns="plan_cible",
        values="nom_cabinet",
        aggfunc="count",
        fill_value=0,
    )

    fit_by_region = df.groupby("region", dropna=False)["fit_kinesuite"].agg(["min", "mean", "max"]).reset_index()

    totals = pd.DataFrame(
        {
            "metric": ["total_leads"],
            "value": [len(df)],
        }
    )

    coverage = pd.DataFrame(
        {
            "metric": [
                "pct_phone",
                "pct_email",
                "pct_website",
                "pct_competitor_detected_true",
            ],
            "value": [
                (df["telephone"].astype(str).str.len() > 0).mean() * 100,
                (df["email"].astype(str).str.len() > 0).mean() * 100,
                (df["site_web"].astype(str).str.len() > 0).mean() * 100,
                (df["competitor_detected"] == True).mean() * 100,
            ],
        }
    )

    return {
        "region_priority": region_priority,
        "type_plan": type_plan,
        "fit_by_region": fit_by_region,
        "totals": totals,
        "coverage": coverage,
    }


def _apply_header_style(ws) -> None:
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for col_range, color in GROUPS.items():
        for col_cells in ws[col_range]:
            for cell in col_cells[:1]:
                cell.fill = PatternFill(fill_type="solid", start_color=color, end_color=color)


def _apply_validations(ws, row_count: int) -> None:
    status_validation = DataValidation(
        type="list",
        formula1='"Nouveau,Contacte,Interesse,Demo planifiee,Refus,Client"',
        allow_blank=True,
    )
    ws.add_data_validation(status_validation)
    status_validation.add(f"AK2:AK{max(2, row_count + 1)}")

    plan_validation = DataValidation(type="list", formula1='"Gold,Agent"', allow_blank=True)
    ws.add_data_validation(plan_validation)
    plan_validation.add(f"AF2:AF{max(2, row_count + 1)}")


def _apply_auto_width(ws) -> None:
    for col in ws.columns:
        col_letter = col[0].column_letter
        max_len = 0
        for cell in col:
            text = str(cell.value) if cell.value is not None else ""
            if len(text) > max_len:
                max_len = len(text)
        ws.column_dimensions[col_letter].width = min(max(10, max_len + 2), 60)


def export_leads_excel(leads: list[dict[str, Any]], output_dir: str | Path = "exports") -> Path:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if leads:
        df = pd.DataFrame(leads)
    else:
        df = _empty_df()

    for col in EXPORT_COLUMNS:
        if col not in df.columns:
            df[col] = ""

    df = df[EXPORT_COLUMNS]
    output_path = out_dir / f"leads_kine_{datetime.now().strftime('%Y-%m-%d')}.xlsx"

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Leads", index=False)

        stats = _build_stats(df)
        start_row = 0
        for key, stat_df in stats.items():
            title_df = pd.DataFrame({"section": [key]})
            title_df.to_excel(writer, sheet_name="Stats", startrow=start_row, index=False, header=False)
            start_row += 1
            stat_df.to_excel(writer, sheet_name="Stats", startrow=start_row, index=True)
            start_row += len(stat_df.index) + 3

        wb = writer.book
        leads_ws = wb["Leads"]
        leads_ws.freeze_panes = "A2"
        _apply_header_style(leads_ws)
        _apply_validations(leads_ws, len(df))
        _apply_auto_width(leads_ws)

        stats_ws = wb["Stats"]
        _apply_auto_width(stats_ws)

    return output_path
