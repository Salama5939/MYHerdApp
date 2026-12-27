import os
import tomllib
import pandas as pd
import psycopg2
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle


def get_db_connection():
    """Connects directly to your live Supabase database using Streamlit secrets."""
    secrets_path = os.path.join(".streamlit", "secrets.toml")
    if not os.path.exists(secrets_path):
        secrets_path = os.path.join("..", ".streamlit", "secrets.toml")

    with open(secrets_path, "rb") as f:
        secrets = tomllib.load(f)

    db_url = secrets.get("FINANCE_DB_URL") or secrets.get("CONNECTION_STRING")
    if not db_url:
        raise ValueError("Database connection string not found in secrets.toml")
    return psycopg2.connect(db_url)


def normalize_category(val) -> str:
    text = str(val).strip() if pd.notna(val) else ""
    if text == "Ewe":
        return "Ewes"
    if text in (
        "(Small) - (Female))",
        "(Small) - (Female)",
        "Small - Female",
        "Small-Female",
    ):
        return "(Small) (Female)"
    if text in ("(Small) - (Male)", "Small - Male", "Small-Male"):
        return "(Small) (Male)"
    return text


def generate_reproduction_report():
    print("Connecting to live Supabase database for Reproductive & Mortality Audit...")
    conn = get_db_connection()

    try:
        df_herd = pd.read_sql("SELECT * FROM herd;", conn)
        df_births = pd.read_sql("SELECT * FROM birth_records;", conn)
        df_audit = pd.read_sql("SELECT * FROM view_reproductive_mortality_audit;", conn)
    finally:
        conn.close()

    # Normalize categories & coerce numeric columns safely
    if not df_herd.empty and "category" in df_herd.columns:
        df_herd["category_norm"] = df_herd["category"].apply(normalize_category)
    else:
        df_herd["category_norm"] = ""

    if not df_births.empty and "lambs_count" in df_births.columns:
        df_births["lambs_count"] = pd.to_numeric(
            df_births["lambs_count"], errors="coerce"
        ).fillna(0)

    total_head = len(df_herd)
    active_head = (
        int((df_herd["status"] == "Active/Healthy").sum())
        if "status" in df_herd.columns
        else 0
    )
    died_head = (
        int((df_herd["status"] == "Died").sum()) if "status" in df_herd.columns else 0
    )
    mortality_rate = (died_head / total_head * 100) if total_head > 0 else 0.0

    total_birth_events = len(df_births)
    total_lambs_born = int(df_births["lambs_count"].sum()) if not df_births.empty else 0
    breeding_ewes = int(df_herd["category_norm"].isin(["Ewes", "Pregnant"]).sum())
    pregnant_count = (
        int(
            (
                (df_herd["category_norm"] == "Pregnant")
                & (df_herd["status"] == "Active/Healthy")
            ).sum()
        )
        if "status" in df_herd.columns
        else int((df_herd["category_norm"] == "Pregnant").sum())
    )
    lambing_rate = (
        (total_lambs_born / breeding_ewes * 100) if breeding_ewes > 0 else 0.0
    )

    pdf_filename = "Report_5_Reproductive_Mortality_Dashboard.pdf"
    doc = SimpleDocTemplate(
        pdf_filename,
        pagesize=letter,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36,
    )
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "Title",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#1A365D"),
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "Sub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#4A5568"),
        spaceAfter=10,
    )
    heading_style = ParagraphStyle(
        "H2",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#2B6CB0"),
        spaceAfter=6,
        spaceBefore=10,
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#2D3748"),
        leading=11,
        spaceAfter=6,
    )
    table_header = ParagraphStyle(
        "TH",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.white,
        fontName="Helvetica-Bold",
    )
    table_cell = ParagraphStyle(
        "TC", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#2D3748")
    )
    table_cell_bold = ParagraphStyle(
        "TCB",
        parent=styles["Normal"],
        fontSize=8,
        textColor=colors.HexColor("#1A365D"),
        fontName="Helvetica-Bold",
    )

    story = [
        Paragraph(
            "Jalila's Farm - Strategic Report #5: Reproductive & Mortality Leakage Dashboard",
            title_style,
        ),
        Paragraph(
            "Live Supabase Database Analysis | Normalized Categories, Lambing Efficiency & Mortality Audit",
            subtitle_style,
        ),
        HRFlowable(
            width="100%", thickness=1.5, color=colors.HexColor("#2B6CB0"), spaceAfter=8
        ),
    ]

    story.append(
        Paragraph("1. Executive Summary & Biological Efficiency KPIs", heading_style)
    )
    story.append(
        Paragraph(
            f"Tracks breeding ewe output and biosecurity leakage across {total_head} registered records "
            f"({active_head} Active/Healthy). Category labels are normalized prior to aggregation.",
            body_style,
        )
    )

    kpi_data = [
        [
            Paragraph("Performance Indicator", table_header),
            Paragraph("Metric Value", table_header),
            Paragraph("Operational Assessment", table_header),
        ],
        [
            Paragraph("Total Breeding Ewes (Ewes + Pregnant)", table_cell),
            Paragraph(f"{breeding_ewes} head", table_cell),
            Paragraph("Core reproductive engine (normalized).", table_cell),
        ],
        [
            Paragraph("Total Recorded Lambs Born", table_cell),
            Paragraph(
                f"{total_lambs_born} lambs ({total_birth_events} events)", table_cell
            ),
            Paragraph("Internal supply supporting replacement pipeline.", table_cell),
        ],
        [
            Paragraph("Estimated Lambing Rate", table_cell),
            Paragraph(f"{lambing_rate:.1f}%", table_cell),
            Paragraph("Lambs born relative to breeding ewes.", table_cell),
        ],
        [
            Paragraph("Flock Mortality Rate", table_cell),
            Paragraph(f"{mortality_rate:.2f}% ({died_head} losses)", table_cell),
            Paragraph("Confirm exit dates for all Died rows in Page 6.", table_cell),
        ],
    ]
    t1 = Table(kpi_data, colWidths=[170, 130, 240], repeatRows=1)
    t1.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2B6CB0")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
            ]
        )
    )
    story.append(t1)
    story.append(Spacer(1, 8))

    story.append(
        Paragraph("2. Detailed Inventory Status & Leakage Breakdown", heading_style)
    )
    audit_data = [
        [
            Paragraph("Animal Category", table_header),
            Paragraph("Status", table_header),
            Paragraph("Headcount", table_header),
            Paragraph("Flock Share (%)", table_header),
        ]
    ]
    for _, row in df_audit.iterrows():
        cat_lbl = normalize_category(row.get("animal_category", ""))
        pct = pd.to_numeric(row.get("percentage_of_total", 0), errors="coerce") or 0.0
        audit_data.append(
            [
                Paragraph(cat_lbl, table_cell_bold),
                Paragraph(str(row.get("animal_status", "")), table_cell),
                Paragraph(f"{row.get('headcount', 0)}", table_cell),
                Paragraph(f"{pct:.2f}%", table_cell),
            ]
        )

    t2 = Table(audit_data, colWidths=[160, 130, 100, 110], repeatRows=1)
    t2.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2B6CB0")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
            ]
        )
    )
    story.append(t2)
    story.append(Spacer(1, 8))

    story.append(
        Paragraph(
            "3. Strategic Biosecurity & Reproductive Recommendations", heading_style
        )
    )
    story.append(
        Paragraph(
            f"• <b>Mortality Leakage Check:</b> Current mortality rate is {mortality_rate:.2f}% ({died_head} losses); verify exit dates on Page 6 Tab 1.",
            body_style,
        )
    )
    story.append(
        Paragraph(
            f"• <b>Reproductive Expansion:</b> Track {pregnant_count} active pregnant ewes for maternity grouping and weaning forecasts.",
            body_style,
        )
    )
    story.append(
        Paragraph(
            "• <b>Birth Record Discipline:</b> Audit birth_records in Page 6 Tab 2 so lambing counts stay reconciled with herd tags.",
            body_style,
        )
    )

    doc.build(story)
    print(f"Successfully generated {pdf_filename} from live Supabase data!")


if __name__ == "__main__":
    generate_reproduction_report()
