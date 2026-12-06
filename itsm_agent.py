"""
itsm_agent.py  —  ITSM Reporting and charting logic
All KPI calculations use pandas only. The LLM is never used for numbers.

Expected columns (case-sensitive):
    Number, Ticket_Type, Priority, State,
    Assignment_Group, Created_At, Resolved_At,
    SLA_Breached, CSAT_Score
"""

from __future__ import annotations

import io
import re
from datetime import date
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

CLOSED_STATES = {"Closed", "Resolved", "Implemented"}
TICKET_TYPES = ["INC", "CHG", "PRB", "REQ"]
PRIORITY_ORDER = ["P1", "P2", "P3", "P4"]

REQUIRED_COLUMNS = {"Ticket_Type", "State", "Created_At"}


def normalize_ticket_type(value: Any) -> str:
    """Normalise ticket type to canonical codes used in the report."""
    if pd.isna(value):
        return "UNKNOWN"
    text = str(value).strip().lower()
    if not text:
        return "UNKNOWN"
    mapping = {
        "incident": "INC",
        "inc": "INC",
        "chg": "CHG",
        "change": "CHG",
        "problem": "PRB",
        "prb": "PRB",
        "request": "REQ",
        "req": "REQ",
    }
    if text in mapping:
        return mapping[text]
    if text.startswith("inc"):
        return "INC"
    if text.startswith("chg"):
        return "CHG"
    if text.startswith("prb"):
        return "PRB"
    if text.startswith("req"):
        return "REQ"
    return text.upper()[:3]


def normalize_priority(value: Any) -> str:
    """Normalise priority values to P1-P4 while leaving unknown values untouched."""
    if pd.isna(value):
        return "UNKNOWN"
    text = str(value).strip().upper()
    if not text:
        return "UNKNOWN"
    if "P1" in text or "CRITICAL" in text:
        return "P1"
    if "P2" in text or "HIGH" in text:
        return "P2"
    if "P3" in text or "MODERATE" in text or "MEDIUM" in text:
        return "P3"
    if "P4" in text or "LOW" in text:
        return "P4"
    match = re.search(r"\b([1-4])\b", text)
    if match:
        return f"P{match.group(1)}"
    return "UNKNOWN"


def normalize_status(value: Any) -> str:
    """Classify state into Open, Closed or Unknown without inventing values."""
    if pd.isna(value):
        return "Unknown"
    text = str(value).strip()
    if not text:
        return "Unknown"
    key = text.lower()
    if key in {"closed", "resolved", "implemented", "done", "complete", "completed"}:
        return "Closed"
    if key in {"open", "in progress", "new", "pending", "waiting", "hold", "active"}:
        return "Open"
    return "Unknown"


# ── Data loading ─────────────────────────────────────────────────────────────

def load_and_validate(file_obj) -> tuple[pd.DataFrame, list[str]]:
    """Load CSV or XLSX from a Streamlit UploadedFile. Returns (df, warnings)."""
    warnings: list[str] = []
    name = getattr(file_obj, "name", "")
    file_obj.seek(0)

    if name.endswith(".xlsx") or name.endswith(".xls"):
        df = pd.read_excel(file_obj)
    else:
        df = pd.read_csv(file_obj)

    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    for col in ["Created_At", "Resolved_At", "Due_At"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], dayfirst=False, errors="coerce")
            n_bad = int(df[col].isna().sum())
            if col == "Created_At" and n_bad:
                warnings.append(f"{n_bad} row(s) have unparseable Created_At and will be excluded from date filters.")

    if "SLA_Breached" in df.columns:
        df["SLA_Breached"] = df["SLA_Breached"].map(
            lambda x: True if str(x).strip().lower() == "true" else (False if str(x).strip().lower() == "false" else None)
        )

    if "CSAT_Score" in df.columns:
        df["CSAT_Score"] = pd.to_numeric(df["CSAT_Score"], errors="coerce")

    if "Number" in df.columns:
        n_dup = int(df["Number"].duplicated().sum())
        if n_dup:
            warnings.append(f"{n_dup} duplicate ticket Number(s) found — keeping first occurrence.")
            df = df.drop_duplicates(subset="Number", keep="first")

    return df, warnings


def dataset_info(df: pd.DataFrame) -> dict:
    created = df["Created_At"].dropna()
    return {
        "total": len(df),
        "date_min": created.min().date() if not created.empty else None,
        "date_max": created.max().date() if not created.empty else None,
        "months": sorted(created.dt.to_period("M").dropna().unique().astype(str)),
        "by_type": df["Ticket_Type"].value_counts().to_dict(),
    }


# ── Filtering ────────────────────────────────────────────────────────────────

def _in_period(df: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Return rows where Created_At falls within [start, end] inclusive."""
    if df.empty or "Created_At" not in df.columns:
        return df.copy()
    s = pd.Timestamp(start)
    e = pd.Timestamp(end).replace(hour=23, minute=59, second=59)
    mask = (df["Created_At"] >= s) & (df["Created_At"] <= e)
    return df.loc[mask].copy()


# ── Reporting pipeline ───────────────────────────────────────────────────────

def calculate_report_data(df: pd.DataFrame, start: date, end: date) -> dict[str, Any]:
    """Centralised filtering and aggregation for all report KPIs and charts."""
    period = _in_period(df, start, end).copy()

    if period.empty:
        empty_kpis = {
            "total_tickets": 0,
            "open_tickets": 0,
            "closed_tickets": 0,
            "open_ticket_rate": 0.0,
            "total_tickets_by_type": {t: 0 for t in TICKET_TYPES},
            "total_open_by_type": {t: 0 for t in TICKET_TYPES},
            "total_closed_by_type": {t: 0 for t in TICKET_TYPES},
            "by_type_status": pd.DataFrame(columns=["Ticket_Type", "State", "Count"]),
            "assignment_group_summary": pd.DataFrame(columns=["Assignment_Group", "Count"]),
            "priority_summary": pd.DataFrame(columns=["Priority", "Count"]),
            "monthly_open_by_type": {"labels": [], "series": {t: [] for t in TICKET_TYPES}},
            "status_by_type": {t: {"open": 0, "closed": 0, "unknown": 0} for t in TICKET_TYPES},
            "filtered": period,
        }
        monthly_series = {"labels": [], "series": {t: [] for t in TICKET_TYPES}}
        return {"kpis": empty_kpis, "filtered": period, "chart_data": empty_kpis, "monthly_series": monthly_series}

    report = period.copy()
    report["Ticket_Type"] = report["Ticket_Type"].map(normalize_ticket_type)
    report["Priority"] = report["Priority"].map(normalize_priority)
    report["State"] = report["State"].map(normalize_status)
    report["Assignment_Group"] = report["Assignment_Group"].fillna("Unassigned").astype(str).str.strip().replace({"": "Unassigned"})

    # KPI totals
    total_tickets = len(report)
    open_tickets = int((report["State"] == "Open").sum())
    closed_tickets = int((report["State"] == "Closed").sum())
    unknown_statuses = int((report["State"] == "Unknown").sum())
    open_ticket_rate = round((open_tickets / total_tickets) * 100, 2) if total_tickets else 0.0

    by_type_status = (
        report.groupby(["Ticket_Type", "State"], dropna=False)
        .size()
        .reset_index(name="Count")
        .sort_values(["Ticket_Type", "Count"], ascending=[True, False])
    )

    total_by_type = report["Ticket_Type"].value_counts().reindex(TICKET_TYPES, fill_value=0).to_dict()
    open_by_type = (
        report[report["State"] == "Open"].groupby("Ticket_Type").size().reindex(TICKET_TYPES, fill_value=0).to_dict()
    )
    closed_by_type = (
        report[report["State"] == "Closed"].groupby("Ticket_Type").size().reindex(TICKET_TYPES, fill_value=0).to_dict()
    )

    # Monthly open tickets by type: chart shows tickets created in each month that are currently open.
    open_rows = report[report["State"] == "Open"].copy()
    month_periods = pd.period_range(start=pd.Period(start, freq="M"), end=pd.Period(end, freq="M"), freq="M")
    month_labels = [p.strftime("%Y-%m") for p in month_periods]
    monthly_details = {t: [] for t in TICKET_TYPES}
    for month in month_periods:
        month_start = pd.Timestamp(month.start_time)
        month_end = pd.Timestamp(month.end_time) + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
        month_rows = open_rows[(open_rows["Created_At"] >= month_start) & (open_rows["Created_At"] <= month_end)]
        for ticket_type in TICKET_TYPES:
            monthly_details[ticket_type].append(int((month_rows["Ticket_Type"] == ticket_type).sum()))

    # Priority summary for balance chart
    priority_valid = report[report["Priority"].isin(PRIORITY_ORDER)].copy()
    priority_summary = (
        priority_valid.groupby("Priority", dropna=False)
        .size()
        .reset_index(name="Count")
        .rename(columns={"Priority": "Priority"})
        .sort_values("Priority")
    )

    # Assignment group summary
    assignment_group_summary = (
        report.groupby("Assignment_Group", dropna=False)
        .size()
        .reset_index(name="Count")
        .rename(columns={"Assignment_Group": "Assignment_Group"})
        .sort_values("Count", ascending=False)
    )

    # Status-by-type breakdown
    status_by_type = {}
    for ticket_type in TICKET_TYPES:
        rows = report[report["Ticket_Type"] == ticket_type]
        status_counts = rows["State"].value_counts().to_dict()
        status_by_type[ticket_type] = {
            "open": int(status_counts.get("Open", 0)),
            "closed": int(status_counts.get("Closed", 0)),
            "unknown": int(status_counts.get("Unknown", 0)),
        }

    kpis = {
        "total_tickets": total_tickets,
        "open_tickets": open_tickets,
        "closed_tickets": closed_tickets,
        "open_ticket_rate": open_ticket_rate,
        "unknown_statuses": unknown_statuses,
        "total_tickets_by_type": total_by_type,
        "total_open_by_type": open_by_type,
        "total_closed_by_type": closed_by_type,
        "by_type_status": by_type_status,
        "assignment_group_summary": assignment_group_summary,
        "priority_summary": priority_summary,
        "monthly_open_by_type": {"labels": month_labels, "series": monthly_details},
        "status_by_type": status_by_type,
        "filtered": report,
    }
    monthly_series = {"labels": month_labels, "series": monthly_details}
    return {"kpis": kpis, "filtered": report, "chart_data": kpis, "monthly_series": monthly_series}


def calculate_kpis(df: pd.DataFrame, start: date, end: date) -> dict[str, Any]:
    """Backward-compatible KPI helper used by the existing report export."""
    report = calculate_report_data(df, start, end)
    period = report["filtered"]
    base = report["kpis"]

    if "SLA_Breached" in period.columns:
        sla_known = period[period["SLA_Breached"].notna()]
        sla_breach = int(sla_known["SLA_Breached"].sum()) if not sla_known.empty else 0
        sla_unknown = int(period["SLA_Breached"].isna().sum())
    else:
        sla_breach = 0
        sla_unknown = 0

    if "CSAT_Score" in period.columns:
        csat_vals = period["CSAT_Score"].dropna()
        avg_csat = round(float(csat_vals.mean()), 2) if not csat_vals.empty else None
        csat_n = len(csat_vals)
    else:
        avg_csat = None
        csat_n = 0

    inc_period = period[period["Ticket_Type"] == "INC"].copy()
    chg_period = period[period["Ticket_Type"] == "CHG"].copy()

    return {
        "period_total": len(period),
        "sla_breaches": sla_breach,
        "sla_unknown_rows": sla_unknown,
        "avg_csat": avg_csat,
        "csat_responses": csat_n,
        "by_type_status": base["by_type_status"],
        "open_incidents": int((inc_period["State"] == "Open").sum()),
        "open_changes": int((chg_period["State"] == "Open").sum()),
        "_inc": inc_period,
        "_chg": chg_period,
    }


# ── Charts ───────────────────────────────────────────────────────────────────

def _pie(ax, values: list[int], labels: list[str], colors: list[str], title: str):
    total = sum(values)
    if total == 0:
        ax.text(0.5, 0.5, "No data", ha="center", va="center", fontsize=12)
        ax.axis("off")
    else:
        _, _, autotexts = ax.pie(
            values,
            labels=labels,
            colors=colors,
            autopct="%1.0f%%",
            startangle=90,
            wedgeprops={"edgecolor": "white", "linewidth": 1.5},
        )
        for at in autotexts:
            at.set_fontsize(11)
    ax.set_title(title, fontsize=13, fontweight="bold", pad=12)


def chart_incidents_open_closed(inc_df: pd.DataFrame) -> "plt.Figure":
    closed = int((inc_df["State"] == "Closed").sum()) if "State" in inc_df.columns else 0
    opened = len(inc_df) - closed
    fig, ax = plt.subplots(figsize=(4.5, 4.5))
    _pie(ax, [opened, closed], ["Open", "Closed"], ["#e05c5c", "#4caf7d"], "Incidents: Open vs Closed")
    fig.tight_layout()
    return fig


def chart_incidents_by_priority(inc_df: pd.DataFrame) -> "plt.Figure":
    priority_order = ["P1", "P2", "P3", "P4"]
    inc_df = inc_df.copy()
    if "Priority" in inc_df.columns:
        inc_df["Priority"] = inc_df["Priority"].map(normalize_priority)
    else:
        inc_df["Priority"] = "UNKNOWN"
    values = [int((inc_df["Priority"] == p).sum()) for p in priority_order]
    colors = ["#c0392b", "#e67e22", "#f1c40f", "#27ae60"]
    fig, ax = plt.subplots(figsize=(6, 4))
    bars = ax.bar(priority_order, values, color=colors, edgecolor="white", linewidth=1.2)
    ax.bar_label(bars, padding=3, fontsize=11)
    ax.set_title("Incidents by Priority", fontsize=13, fontweight="bold")
    ax.set_ylabel("Count")
    ax.set_ylim(0, max(values) * 1.25 if any(values) else 1)
    ax.spines[["top", "right"]].set_visible(False)
    plt.xticks(rotation=15, ha="right")
    fig.tight_layout()
    return fig


def chart_changes_open_closed(chg_df: pd.DataFrame) -> "plt.Figure":
    closed = int((chg_df["State"] == "Closed").sum()) if "State" in chg_df.columns else 0
    opened = len(chg_df) - closed
    fig, ax = plt.subplots(figsize=(4.5, 4.5))
    _pie(ax, [opened, closed], ["Open", "Closed"], ["#e08c2c", "#4f8ef7"], "Changes: Open vs Closed")
    fig.tight_layout()
    return fig


def chart_monthly_open_by_type(report: dict[str, Any]) -> "plt.Figure":
    monthly = report.get("monthly_open_by_type", {"labels": [], "series": {}})
    labels = monthly.get("labels", [])
    series_dict = monthly.get("series", {})
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    if not labels:
        ax.text(0.5, 0.5, "No open tickets in this period", ha="center", va="center")
        ax.set_axis_off()
        return fig

    x = range(len(labels))
    colors = {"INC": "#4F8EF7", "CHG": "#2E9B80", "PRB": "#F39C12", "REQ": "#A66CFF"}
    for ticket_type in TICKET_TYPES:
        values = series_dict.get(ticket_type, [0] * len(labels))
        ax.plot(list(x), values, label=ticket_type, color=colors.get(ticket_type, "#666666"), marker="o", linewidth=2.4)
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, rotation=45, ha="right")
    ax.set_title("Monthly Open Tickets by Type", fontsize=13, fontweight="bold")
    ax.set_xlabel("Month")
    ax.set_ylabel("Open tickets")
    ax.grid(alpha=0.2)
    ax.legend(title="Ticket type")
    fig.tight_layout()
    return fig


def chart_ticket_priorities_by_type(report: dict[str, Any]) -> "plt.Figure":
    filtered = report.get("filtered", pd.DataFrame())
    if filtered.empty:
        fig, ax = plt.subplots(figsize=(8, 4))
        ax.text(0.5, 0.5, "No ticket data", ha="center", va="center")
        ax.set_axis_off()
        return fig

    plot_df = filtered.copy()
    plot_df["Priority"] = plot_df["Priority"].map(normalize_priority)
    plot_df = plot_df[plot_df["Priority"].isin(PRIORITY_ORDER)].copy()
    if plot_df.empty:
        fig, ax = plt.subplots(figsize=(8, 4))
        ax.text(0.5, 0.5, "No priority data", ha="center", va="center")
        ax.set_axis_off()
        return fig
    matrix = pd.crosstab(plot_df["Ticket_Type"], plot_df["Priority"], dropna=False)
    matrix = matrix.reindex(TICKET_TYPES, fill_value=0)
    priority_colors = {"P1": "#d73027", "P2": "#fc8d59", "P3": "#fee08b", "P4": "#91cf60"}
    fig, ax = plt.subplots(figsize=(9, 4))
    left = None
    for p in PRIORITY_ORDER:
        values = matrix[p].tolist()
        ax.barh(TICKET_TYPES, values, left=left, color=priority_colors.get(p, "#555555"), edgecolor="white", label=p)
        if left is None:
            left = values
        else:
            left = [a + b for a, b in zip(left, values)]
    ax.set_title("Ticket Priorities by Type", fontsize=13, fontweight="bold")
    ax.set_xlabel("Ticket count")
    ax.set_ylabel("Ticket type")
    ax.invert_yaxis()
    ax.legend(title="Priority")
    fig.tight_layout()
    return fig


def chart_assignment_group_distribution(report: dict[str, Any]) -> "plt.Figure":
    filtered = report.get("filtered", pd.DataFrame())
    fig, ax = plt.subplots(figsize=(7, 5))
    if filtered.empty:
        ax.text(0.5, 0.5, "No assignment data", ha="center", va="center")
        ax.set_axis_off()
        return fig

    groups = filtered["Assignment_Group"].fillna("Unassigned").astype(str).str.strip().replace({"": "Unassigned"})
    value_counts = groups.value_counts()
    if value_counts.empty:
        ax.text(0.5, 0.5, "No assignment group data", ha="center", va="center")
        ax.set_axis_off()
        return fig

    if len(value_counts) > 8:
        top = value_counts.head(7)
        other = value_counts.iloc[7:].sum()
        display = pd.concat([top, pd.Series({"Other": other})])
    else:
        display = value_counts
    colors = plt.cm.tab20(np.arange(len(display)))
    wedges, texts, autotexts = ax.pie(
        display.values,
        labels=[f"{g} ({v})" for g, v in display.items()],
        autopct="%1.0f%%",
        startangle=90,
        colors=colors,
        wedgeprops={"edgecolor": "white", "linewidth": 1.5},
    )
    for at in autotexts:
        at.set_fontsize(10)
    ax.set_title("Tickets by Assignment Group", fontsize=13, fontweight="bold")
    fig.tight_layout()
    return fig


def chart_status_by_type(report: dict[str, Any], ticket_type: str = "INC") -> "plt.Figure":
    filtered = report.get("filtered", pd.DataFrame())
    fig, ax = plt.subplots(figsize=(6, 5))
    if filtered.empty:
        ax.text(0.5, 0.5, "No tickets match this type", ha="center", va="center")
        ax.set_axis_off()
        return fig

    selected = filtered[filtered["Ticket_Type"] == ticket_type].copy() if "Ticket_Type" in filtered.columns else filtered.iloc[0:0]
    if selected.empty:
        ax.text(0.5, 0.5, f"No {ticket_type} tickets in this period", ha="center", va="center")
        ax.set_axis_off()
        return fig

    selected["State"] = selected["State"].map(normalize_status)
    open_count = int((selected["State"] == "Open").sum())
    closed_count = int((selected["State"] == "Closed").sum())
    unknown_count = int((selected["State"] == "Unknown").sum())
    values = [open_count, closed_count]
    labels = ["Open", "Closed"]
    colors = ["#f39c12", "#2e9b80"]
    if sum(values) == 0:
        ax.text(0.5, 0.5, f"No valid status for {ticket_type}", ha="center", va="center")
        ax.set_axis_off()
        return fig

    _, _, autotexts = ax.pie(values, labels=labels, autopct="%1.0f%%", startangle=90, colors=colors,
                             wedgeprops={"edgecolor": "white", "linewidth": 1.5})
    for at in autotexts:
        at.set_fontsize(10)
    ax.set_title(f"{ticket_type} Ticket Status", fontsize=13, fontweight="bold")
    fig.tight_layout()
    return fig


def fig_to_png_bytes(fig: "plt.Figure") -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    buf.seek(0)
    return buf.read()


# ── PowerPoint export ────────────────────────────────────────────────────────

def build_pptx(
    kpis: dict,
    period_label: str,
    info: dict,
    fig1: "plt.Figure",
    fig2: "plt.Figure",
    fig3: "plt.Figure",
) -> bytes:
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN

    prs = Presentation()
    prs.slide_width = Inches(13.33)
    prs.slide_height = Inches(7.5)

    DARK = RGBColor(0x1C, 0x23, 0x33)
    LIGHT = RGBColor(0xFF, 0xFF, 0xFF)
    BLUE = RGBColor(0x4F, 0x8E, 0xF7)
    GRAY = RGBColor(0x88, 0x92, 0xA4)
    blank = prs.slide_layouts[6]

    def add_rect(slide, l, t, w, h, color):
        shape = slide.shapes.add_shape(1, Inches(l), Inches(t), Inches(w), Inches(h))
        shape.fill.solid()
        shape.fill.fore_color.rgb = color
        shape.line.fill.background()
        return shape

    def add_text(slide, text, l, t, w, h, size=18, bold=False, color=DARK, align=PP_ALIGN.LEFT, wrap=True):
        txb = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
        tf = txb.text_frame
        tf.word_wrap = wrap
        p = tf.paragraphs[0]
        p.alignment = align
        run = p.add_run()
        run.text = text
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color
        return txb

    def add_image_bytes(slide, img_bytes: bytes, l, t, w, h):
        slide.shapes.add_picture(io.BytesIO(img_bytes), Inches(l), Inches(t), Inches(w), Inches(h))

    s1 = prs.slides.add_slide(blank)
    add_rect(s1, 0, 0, 13.33, 7.5, DARK)
    add_text(s1, "IT Support Ticket Report", 1, 2.2, 11, 1.2, size=36, bold=True, color=LIGHT, align=PP_ALIGN.CENTER)
    add_text(s1, f"Reporting period: {period_label}", 1, 3.6, 11, 0.6, size=20, color=BLUE, align=PP_ALIGN.CENTER)
    add_text(s1, f"Dataset: {info['total']} tickets  |  {info['date_min']} → {info['date_max']}", 1, 4.4, 11, 0.5, size=14, color=GRAY, align=PP_ALIGN.CENTER)

    s2 = prs.slides.add_slide(blank)
    add_rect(s2, 0, 0, 13.33, 0.7, DARK)
    add_text(s2, "KPI Summary", 0.3, 0.1, 12, 0.55, size=22, bold=True, color=LIGHT)

    kpi_items = [
        ("Total tickets in period", str(kpis["period_total"])),
        ("SLA breaches", str(kpis["sla_breaches"]) + (f"  (of {kpis['period_total'] - kpis['sla_unknown_rows']} with known status)" if kpis["sla_unknown_rows"] else "")),
        ("Average CSAT", f"{kpis['avg_csat']} / 5  (n={kpis['csat_responses']})" if kpis["avg_csat"] is not None else "N/A (no scores)"),
        ("Open Incidents", str(kpis["open_incidents"])),
        ("Open Changes", str(kpis["open_changes"])),
    ]
    for idx, (label, value) in enumerate(kpi_items):
        y = 0.9 + idx * 1.1
        add_rect(s2, 0.4, y, 12.5, 0.85, RGBColor(0xF4, 0xF6, 0xFB))
        add_text(s2, label, 0.6, y + 0.05, 7, 0.75, size=16, color=DARK)
        add_text(s2, value, 8.5, y + 0.05, 4, 0.75, size=16, bold=True, color=BLUE, align=PP_ALIGN.RIGHT)

    s3 = prs.slides.add_slide(blank)
    add_rect(s3, 0, 0, 13.33, 0.7, DARK)
    add_text(s3, "Ticket Breakdown by Type and Status", 0.3, 0.1, 12, 0.55, size=22, bold=True, color=LIGHT)

    bts = kpis["by_type_status"]
    if bts.empty:
        add_text(s3, "No tickets in selected period.", 0.5, 1.0, 12, 1, size=16, color=GRAY)
    else:
        col_widths = [3.5, 4.5, 2.0]
        headers = ["Ticket Type", "Status", "Count"]
        header_y = 0.85
        for ci, (hdr, cw) in enumerate(zip(headers, col_widths)):
            cx = 0.5 + sum(col_widths[:ci])
            add_rect(s3, cx, header_y, cw - 0.05, 0.4, DARK)
            add_text(s3, hdr, cx + 0.1, header_y + 0.03, cw - 0.15, 0.35, size=13, bold=True, color=LIGHT)
        for ri, row in enumerate(bts.itertuples()):
            ry = 1.35 + ri * 0.38
            row_bg = RGBColor(0xF4, 0xF6, 0xFB) if ri % 2 == 0 else LIGHT
            values = [row.Ticket_Type, row.State, str(row.Count)]
            for ci, (val, cw) in enumerate(zip(values, col_widths)):
                cx = 0.5 + sum(col_widths[:ci])
                add_rect(s3, cx, ry, cw - 0.05, 0.36, row_bg)
                add_text(s3, val, cx + 0.1, ry + 0.02, cw - 0.15, 0.33, size=12, color=DARK)
            if ry > 6.8:
                add_text(s3, "… (truncated — see full data in application)", 0.5, ry + 0.4, 12, 0.4, size=11, color=GRAY)
                break

    s4 = prs.slides.add_slide(blank)
    add_rect(s4, 0, 0, 13.33, 0.7, DARK)
    add_text(s4, "Incident Analysis", 0.3, 0.1, 12, 0.55, size=22, bold=True, color=LIGHT)
    add_image_bytes(s4, fig_to_png_bytes(fig1), 0.3, 0.85, 5.0, 5.0)
    add_image_bytes(s4, fig_to_png_bytes(fig2), 5.8, 0.85, 7.0, 5.5)

    s5 = prs.slides.add_slide(blank)
    add_rect(s5, 0, 0, 13.33, 0.7, DARK)
    add_text(s5, "Change Analysis", 0.3, 0.1, 12, 0.55, size=22, bold=True, color=LIGHT)
    add_image_bytes(s5, fig_to_png_bytes(fig3), 4.0, 0.85, 5.5, 5.5)

    s6 = prs.slides.add_slide(blank)
    add_rect(s6, 0, 0, 13.33, 0.7, DARK)
    add_text(s6, "Data Limitations & Notes", 0.3, 0.1, 12, 0.55, size=22, bold=True, color=LIGHT)
    notes = [
        f"• Reporting period: {period_label} (tickets created within this range).",
        f"• Open / Closed definition: Closed = State in {sorted(CLOSED_STATES)}. All other states = Open.",
        "• SLA breach count excludes rows where SLA_Breached is missing (unknown).",
        "• Average CSAT excludes rows with no score. Response count shown alongside average.",
        "• Historical month-end snapshots are not available — open ticket count reflects current State, not a point-in-time view.",
        "• SLA compliance is not recalculated from dates; the SLA_Breached field is used as supplied.",
    ]
    for i, note in enumerate(notes):
        add_text(s6, note, 0.5, 0.85 + i * 0.85, 12.3, 0.75, size=14, color=DARK)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
