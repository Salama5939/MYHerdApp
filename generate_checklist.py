from datetime import datetime
import os
import tomllib
import pandas as pd
import psycopg2
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

SALE_EXIT_STATUSES = {"Sold"}
NON_SALE_EXIT_STATUSES = {"Slaughtered", "Died", "Zakate", "Donate", "LostTag#"}


def get_db_connection():
    secrets_path = os.path.join(".streamlit", "secrets.toml")
    with open(secrets_path, "rb") as f:
        secrets = tomllib.load(f)
    db_url = secrets.get("FINANCE_DB_URL") or secrets.get("CONNECTION_STRING")
    if not db_url:
        raise ValueError(
            "Missing FINANCE_DB_URL or CONNECTION_STRING in .streamlit/secrets.toml"
        )
    return psycopg2.connect(db_url)


def generate_checklist_files():
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    conn = get_db_connection()
    try:
        df_herd = pd.read_sql(
            """
            SELECT tag_no, status, purchase_price, sale_price, sale_date
            FROM public.herd;
            """,
            conn,
        )  # type: ignore
        df_weights = pd.read_sql(
            """
            SELECT id, tag_no, weigh_date, feed_consumed_since_last_kg, feed_cost, comments
            FROM public.weight_logs;
            """,
            conn,
        )  # type: ignore
    finally:
        conn.close()

    df_herd["status_clean"] = df_herd["status"].fillna("").astype(str).str.strip()
    df_herd["purchase_price_num"] = pd.to_numeric(
        df_herd["purchase_price"], errors="coerce"
    )
    df_herd["sale_price_num"] = pd.to_numeric(df_herd["sale_price"], errors="coerce")
    df_weights["feed_consumed_num"] = pd.to_numeric(
        df_weights["feed_consumed_since_last_kg"], errors="coerce"
    ).fillna(0.0)
    df_weights["feed_cost_num"] = pd.to_numeric(
        df_weights["feed_cost"], errors="coerce"
    )
    df_weights["comments_clean"] = df_weights["comments"].fillna("").astype(str)

    checklist_rows = []

    # 1. Missing/Zero Purchase Price (all herd rows — triage born vs. bought manually)
    missing_purchase = df_herd[
        df_herd["purchase_price_num"].isna() | (df_herd["purchase_price_num"] <= 0)
    ]
    for _, row in missing_purchase.iterrows():
        checklist_rows.append(
            {
                "Category": "Herd Purchase Price",
                "Identifier": f"Tag #{row['tag_no']}",
                "Details": (
                    f"Status: {row['status_clean']} "
                    "(Missing/Zero Purchase Price — verify born vs. bought)"
                ),
                "Status": "[  ] Pending",
            }
        )

    # 2A. Sale Off-Take (Sold) — requires BOTH sale_price > 0 and sale_date
    sold_animals = df_herd[df_herd["status_clean"].isin(SALE_EXIT_STATUSES)]
    missing_sold_info = sold_animals[
        sold_animals["sale_price_num"].isna()
        | (sold_animals["sale_price_num"] <= 0)
        | sold_animals["sale_date"].isna()
    ]
    for _, row in missing_sold_info.iterrows():
        reasons = []
        if pd.isna(row["sale_price_num"]) or row["sale_price_num"] <= 0:
            reasons.append("Sale Price")
        if pd.isna(row["sale_date"]):
            reasons.append("Sale Date")
        checklist_rows.append(
            {
                "Category": "Sale Off-Take (Sold)",
                "Identifier": f"Tag #{row['tag_no']}",
                "Details": f"Status: Sold (Missing {' & '.join(reasons)})",
                "Status": "[  ] Pending",
            }
        )

    # 2B. Non-Sale Exits — only flag missing exit/sale date
    non_sale_exits = df_herd[df_herd["status_clean"].isin(NON_SALE_EXIT_STATUSES)]
    missing_exit_date = non_sale_exits[non_sale_exits["sale_date"].isna()]
    for _, row in missing_exit_date.iterrows():
        checklist_rows.append(
            {
                "Category": "Non-Sale Exit Date",
                "Identifier": f"Tag #{row['tag_no']}",
                "Details": (
                    f"Status: {row['status_clean']} "
                    "(Missing Exit/Event Date; zero sale price allowed)"
                ),
                "Status": "[  ] Pending",
            }
        )

    # 3. Weight logs with missing/zero feed cost — exclude baseline / nursing-origin stocktakes
    is_baseline_or_nursing = (df_weights["feed_consumed_num"] <= 0) | df_weights[
        "comments_clean"
    ].str.contains(
        "First Stock Take|BASELINE|Nursed|Nursing|Small",
        case=False,
        regex=True,
        na=False,
    )
    missing_feed_cost = df_weights[
        (~is_baseline_or_nursing)
        & (df_weights["feed_cost_num"].isna() | (df_weights["feed_cost_num"] <= 0))
    ]
    for _, item in missing_feed_cost.iterrows():
        weigh_str = (
            str(item["weigh_date"])[:10] if pd.notna(item["weigh_date"]) else "N/A"
        )
        checklist_rows.append(
            {
                "Category": "Weight Log Feed Cost",
                "Identifier": f"Log ID {item['id']} (Tag #{item['tag_no']})",
                "Details": f"Weigh Date: {weigh_str} (Missing/Zero Feed Cost)",
                "Status": "[  ] Pending",
            }
        )

    # Write CSV (always include headers even if empty)
    columns = ["Category", "Identifier", "Details", "Status"]
    df_checklist = pd.DataFrame(checklist_rows, columns=columns)
    df_checklist["Generated_At"] = generated_at
    df_checklist.to_csv("Farm_Data_Cleanup_Checklist.csv", index=False)

    # Build PDF
    pdf_filename = "Farm_Data_Cleanup_Checklist.pdf"
    doc = SimpleDocTemplate(
        pdf_filename,
        pagesize=letter,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "Title",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#1A365D"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "Sub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#4A5568"),
        spaceAfter=10,
    )
    header_style = ParagraphStyle(
        "HHead",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.white,
        fontName="Helvetica-Bold",
    )
    cell_style = ParagraphStyle(
        "Cell",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#2D3748"),
    )

    story = [
        Paragraph("Jalila's Farm - Data Cleanup & Verification Checklist", title_style),
        Paragraph(
            f"Generated: {generated_at} | Total pending items: {len(checklist_rows)}",
            subtitle_style,
        ),
        Paragraph(
            "Checks: purchase prices, Sold price/date, non-sale exit dates, and non-baseline weight log feed costs.",
            subtitle_style,
        ),
        HRFlowable(
            width="100%",
            thickness=1.5,
            color=colors.HexColor("#2B6CB0"),
            spaceAfter=10,
        ),
    ]

    table_data = [
        [
            Paragraph("Task Category", header_style),
            Paragraph("Target Item / Identifier", header_style),
            Paragraph("Issue Details", header_style),
            Paragraph("Done", header_style),
        ]
    ]

    if checklist_rows:
        for row in checklist_rows:
            table_data.append(
                [
                    Paragraph(row["Category"], cell_style),
                    Paragraph(row["Identifier"], cell_style),
                    Paragraph(row["Details"], cell_style),
                    Paragraph(row["Status"], cell_style),
                ]
            )
    else:
        table_data.append(
            [
                Paragraph("All Clear", cell_style),
                Paragraph("-", cell_style),
                Paragraph("No pending data cleanup items found.", cell_style),
                Paragraph("[OK]", cell_style),
            ]
        )

    t = Table(table_data, colWidths=[115, 115, 242, 60], repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2B6CB0")),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ]
        )
    )

    story.append(t)
    story.append(Spacer(1, 8))
    doc.build(story)
    print(
        f"Checklist PDF and CSV generated ({len(checklist_rows)} pending items) at {generated_at}."
    )


if __name__ == "__main__":
    generate_checklist_files()
