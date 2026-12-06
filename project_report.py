"""Project report builders (Excel + PDF) for the Project Workspace.

Pure functions: no Streamlit dependency, so they can be tested directly.
Nothing is invented here - every value comes from the workflow outputs that
are passed in. Free-form model output is only re-laid-out (split into
headings / bullet items / tables), never rewritten.
"""
from __future__ import annotations

import re
from io import BytesIO
from xml.sax.saxutils import escape

import pandas as pd

MEETING_HEADINGS = [
    "List of participants", "Date & time of call", "Summary of call",
    "Decisions Made", "Action Items",
]
TASK_LABELS = ["Name", "Description", "Priority", "Type", "Dependencies", "Assignee"]
EFFORT_LABELS = ["Name", "Estimated Hours", "Rate", "Total Cost", "Complexity",
                 "Contingency", "Final Cost", "Assigned Role"]

# ──────────────────────────────────────────────────────────
# TEXT HELPERS
# ──────────────────────────────────────────────────────────
_BULLET_PREFIX = re.compile(r"^\s*(?:[•·▪●○◦*\-–—]+|\d+[.)])\s+")


def strip_bullet(line: str) -> str:
    """Remove list markers and markdown emphasis from one line of model output."""
    line = (line or "").strip()
    line = _BULLET_PREFIX.sub("", line)
    line = re.sub(r"^#{1,6}\s*", "", line)
    return line.replace("**", "").replace("__", "").strip()


def split_sections(text: str, known_headings: list[str] | None = None) -> list[tuple[str, list[str]]]:
    """Split free-form model text into [(heading, [items])].

    A heading is a known heading, a markdown '#' line, a whole-line bold line,
    or a short line without list marker that ends with ':'. Everything else is
    an item. Text before the first heading is kept under 'General'.
    """
    known = [h.lower() for h in (known_headings or [])]
    sections: list[tuple[str, list[str]]] = []
    current_head, current_items = None, []

    def flush():
        if current_head is not None or current_items:
            sections.append((current_head or "General", list(current_items)))

    for raw in (text or "").splitlines():
        if not raw.strip():
            continue
        plain = strip_bullet(raw)
        if not plain:
            continue
        is_marked = bool(_BULLET_PREFIX.match(raw))
        lowered = plain.lower().rstrip(":").strip()
        head = None
        rest = ""
        for k in known:
            if lowered.startswith(k) and not is_marked:
                head = plain[: len(k)].strip()
                rest = plain[len(k):].lstrip(" :").strip()
                break
        if head is None and not is_marked:
            stripped = raw.strip()
            if re.match(r"^#{1,6}\s", stripped) or re.fullmatch(r"\*\*[^*]+\*\*:?", stripped):
                head = plain.rstrip(":").strip()
            elif plain.endswith(":") and len(plain) <= 80:
                head = plain.rstrip(":").strip()
        if head is not None:
            flush()
            current_head, current_items = head, []
            if rest:
                current_items.append(rest)
        else:
            current_items.append(plain)
    flush()
    return sections


def split_action_item(item: str) -> tuple[str, str]:
    """'Task — Owner' -> (task, owner). Owner is '' when it cannot be split."""
    parts = re.split(r"\s+[—–-]\s+", item.strip())
    if len(parts) >= 2:
        return " - ".join(parts[:-1]).strip(), parts[-1].strip()
    return item.strip(), ""


def non_field_lines(text: str, labels: list[str]) -> list[str]:
    """Lines of `text` that are not 'Label: value' task fields or 'TASK n:' markers.

    Used to keep things like the effort assumptions note, which the
    table parser would otherwise drop.
    """
    out = []
    for raw in (text or "").splitlines():
        plain = strip_bullet(raw)
        if not plain:
            continue
        if re.match(r"^TASK\b[^:]*:?\s*$", plain, re.I):
            continue
        if any(plain.lower().startswith(lbl.lower() + ":") for lbl in labels):
            continue
        out.append(plain)
    return out


# ──────────────────────────────────────────────────────────
# EXCEL
# ──────────────────────────────────────────────────────────
_NAVY = "1F4E79"
_EMPTY_NOTE = "Not completed in the workflow yet."


def _style_header(ws, ncols: int):
    from openpyxl.styles import Alignment, Font, PatternFill
    for c in range(1, ncols + 1):
        cell = ws.cell(row=1, column=c)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=_NAVY)
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"


def _style_body(ws, widths: list[int]):
    from openpyxl.styles import Alignment
    from openpyxl.utils import get_column_letter
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)


def _write_sections(ws, text: str, known=None, owner_column=False):
    """Write 'Section | Item (| Owner)' rows. Falls back to one line per row."""
    from openpyxl.styles import Font
    headers = ["Section", "Item"] + (["Owner"] if owner_column else [])
    ws.append(headers)
    if not (text or "").strip():
        ws.append(["", _EMPTY_NOTE] + ([""] if owner_column else []))
    else:
        for heading, items in split_sections(text, known):
            first = True
            if not items:
                items = [""]
            for item in items:
                owner = ""
                if owner_column and "action" in heading.lower():
                    item, owner = split_action_item(item)
                row = [heading if first else "", item] + ([owner] if owner_column else [])
                ws.append(row)
                if first:
                    ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
                first = False
    _style_header(ws, len(headers))
    _style_body(ws, [30, 95] + ([28] if owner_column else []))


def _write_table(ws, df: pd.DataFrame, raw_text: str, widths: dict[str, int]):
    if df is None or df.empty:
        ws.append(["Content"])
        lines = [strip_bullet(l) for l in (raw_text or "").splitlines() if l.strip()]
        for line in lines or [_EMPTY_NOTE]:
            ws.append([line])
        _style_header(ws, 1)
        _style_body(ws, [110])
        return
    cols = list(df.columns)
    ws.append(cols)
    for rec in df.fillna("").itertuples(index=False):
        ws.append(list(rec))
    _style_header(ws, len(cols))
    _style_body(ws, [widths.get(c, 18) for c in cols])


def build_excel(meeting: str, tasks_text: str, tasks_df: pd.DataFrame,
                effort_text: str, effort_df: pd.DataFrame, risks: str) -> bytes:
    """Workbook with Meeting, Tasks, Effort and Risks sheets, all populated."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Meeting"
    _write_sections(ws, meeting, MEETING_HEADINGS, owner_column=True)

    ws = wb.create_sheet("Tasks")
    _write_table(ws, tasks_df, tasks_text,
                 {"Name": 34, "Description": 70, "Priority": 12, "Type": 14,
                  "Dependencies": 30, "Assignee": 22})

    ws = wb.create_sheet("Effort")
    _write_table(ws, effort_df, effort_text,
                 {"Name": 34, "Hours": 12, "Rate": 14, "Total Cost": 14, "Complexity": 14,
                  "Contingency": 14, "Final Cost": 14, "Assigned Role": 26})
    if effort_df is not None and not effort_df.empty:
        notes = non_field_lines(effort_text, EFFORT_LABELS)
        if notes:  # assumptions note etc. - keep it with the table
            ws.append([])
            ws.append(["Assumptions and notes"])
            ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
            for n in notes:
                ws.append([n])
                ws.merge_cells(start_row=ws.max_row, start_column=1, end_row=ws.max_row,
                               end_column=max(len(effort_df.columns), 2))

    ws = wb.create_sheet("Risks")
    _write_sections(ws, risks, None)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


# ──────────────────────────────────────────────────────────
# PDF
# ──────────────────────────────────────────────────────────
_PDF_REPLACEMENTS = {
    "\u2011": "-", "\u2010": "-", "\u2012": "-", "\u2212": "-", "\u2192": "->", "\u2190": "<-",
    "\u2265": ">=", "\u2264": "<=", "\u2713": "v", "\u2714": "v", "\u2705": "v",
    "\u00a0": " ", "\u200b": "", "\u2009": " ", "\u202f": " ", "\u25aa": "-",
}


def _pdf_safe(text: str) -> str:
    """Helvetica is WinAnsi (cp1252): map/replace what it cannot draw."""
    text = str(text if text is not None else "")
    for src, dst in _PDF_REPLACEMENTS.items():
        text = text.replace(src, dst)
    return text.encode("cp1252", errors="replace").decode("cp1252")


def _p(text: str) -> str:
    return escape(_pdf_safe(text))


def build_pdf(info: dict, meeting: str, tasks_df: pd.DataFrame, tasks_text: str,
              effort_df: pd.DataFrame, effort_text: str, risks: str) -> bytes:
    """Professional project report.

    info = {"title", "generated", "model", "user", "status": [(step, status), ...]}
    """
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import (HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate,
                                    Spacer, Table, TableStyle)

    ACCENT = colors.HexColor("#1F4E79")
    INK = colors.HexColor("#1F2937")
    MUTED = colors.HexColor("#6B7280")
    RULE = colors.HexColor("#D1D5DB")
    BAND = colors.HexColor("#F3F4F6")
    PAGE_W = A4[0] - 40 * mm  # usable width (20 mm side margins)

    S = {
        "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=26, leading=30,
                                textColor=ACCENT, spaceAfter=4, alignment=TA_LEFT),
        "subtitle": ParagraphStyle("subtitle", fontName="Helvetica", fontSize=11, leading=15,
                                   textColor=MUTED, spaceAfter=10),
        "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=15, leading=19,
                             textColor=ACCENT, spaceBefore=16, spaceAfter=3, keepWithNext=1),
        "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11, leading=14,
                             textColor=INK, spaceBefore=9, spaceAfter=3, keepWithNext=1),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=14,
                               textColor=INK, spaceAfter=3),
        "bullet": ParagraphStyle("bullet", fontName="Helvetica", fontSize=9.5, leading=14,
                                 textColor=INK, leftIndent=12, bulletIndent=2, spaceAfter=2),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8.5, leading=11.5,
                               textColor=INK),
        "cellhead": ParagraphStyle("cellhead", fontName="Helvetica-Bold", fontSize=8,
                                   leading=11, textColor=colors.white),
        "label": ParagraphStyle("label", fontName="Helvetica-Bold", fontSize=8, leading=13,
                                textColor=MUTED),
        "value": ParagraphStyle("value", fontName="Helvetica", fontSize=9.5, leading=13,
                                textColor=INK),
        "note": ParagraphStyle("note", fontName="Helvetica-Oblique", fontSize=9, leading=13,
                               textColor=MUTED),
    }

    def para(text, style="body"):
        return Paragraph(_p(text), S[style])

    def bullet(text):
        """Bullet item; a short 'Label: value' lead-in is emphasised."""
        m = re.match(r"^([^:]{2,60}):\s+(.+)$", text)
        body = f"<b>{_p(m.group(1))}:</b> {_p(m.group(2))}" if m else _p(text)
        return Paragraph(body, S["bullet"], bulletText="\u2022")

    def heading(number, title):
        rule = HRFlowable(width="100%", thickness=0.8, color=ACCENT, spaceBefore=0, spaceAfter=6)
        rule.keepWithNext = 1  # keep the heading + rule together with the content that follows
        return [Paragraph(f"{number}. {_p(title)}", S["h1"]), rule]

    def grid(data, widths, header=True):
        t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
        style = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
        ]
        if header:
            style += [("BACKGROUND", (0, 0), (-1, 0), ACCENT),
                      ("VALIGN", (0, 0), (-1, 0), "MIDDLE")]
            for r in range(2, len(data), 2):
                style.append(("BACKGROUND", (0, r), (-1, r), BAND))
        t.setStyle(TableStyle(style))
        return t

    story = []

    # ── Title block + project information ────────────────
    story += [Paragraph(_p(info.get("title", "Project Report")), S["title"]),
              Paragraph("Meeting analysis, task plan, effort estimation and risk assessment", S["subtitle"]),
              HRFlowable(width="100%", thickness=2, color=ACCENT, spaceAfter=10)]
    meta = [
        [Paragraph("GENERATED", S["label"]), para(info.get("generated", ""), "value"),
         Paragraph("PREPARED BY", S["label"]), para(info.get("user", ""), "value")],
        [Paragraph("AI MODEL", S["label"]), para(info.get("model", ""), "value"),
         Paragraph("TOOL", S["label"]), para("AI PM Assistant", "value")],
    ]
    mt = Table(meta, colWidths=[26 * mm, 59 * mm, 26 * mm, 59 * mm])
    mt.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 0),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story += [mt, Spacer(1, 6)]
    status_rows = [[Paragraph("Workflow step", S["cellhead"]), Paragraph("Status", S["cellhead"])]]
    for step, state in info.get("status", []):
        status_rows.append([para(step, "cell"), para(state, "cell")])
    story += [grid(status_rows, [PAGE_W * 0.55, PAGE_W * 0.45])]

    n = 0

    # ── 1. Meeting analysis ──────────────────────────────
    if (meeting or "").strip():
        n += 1
        story += heading(n, "Meeting Analysis")
        for head, items in split_sections(meeting, MEETING_HEADINGS):
            block = [Paragraph(_p(head), S["h2"])]
            if "action" in head.lower() and items:
                rows = [[Paragraph("Action", S["cellhead"]), Paragraph("Owner", S["cellhead"])]]
                for it in items:
                    task, owner = split_action_item(it)
                    rows.append([para(task, "cell"), para(owner or "Not specified", "cell")])
                story += block + [grid(rows, [PAGE_W * 0.68, PAGE_W * 0.32])]
            else:
                if not items:
                    items = ["Not specified"]
                story += block + [bullet(it) for it in items]

    # ── 2. Tasks ─────────────────────────────────────────
    if (tasks_text or "").strip():
        n += 1
        story += heading(n, "Task & Project Plan")
        if tasks_df is not None and not tasks_df.empty:
            df = tasks_df.fillna("")
            for col in TASK_LABELS:
                if col not in df.columns:
                    df[col] = ""
            rows = [[Paragraph(h, S["cellhead"]) for h in
                     ["#", "Task", "Priority", "Type", "Dependencies", "Assignee"]]]
            for i, r in enumerate(df.itertuples(index=False), start=1):
                rec = {c: v for c, v in zip(df.columns, r)}
                name = f"<b>{_p(rec['Name'] or 'Not specified')}</b>"
                if rec["Description"]:
                    name += f"<br/>{_p(rec['Description'])}"
                rows.append([para(str(i), "cell"), Paragraph(name, S["cell"]),
                             para(rec["Priority"] or "-", "cell"), para(rec["Type"] or "-", "cell"),
                             para(rec["Dependencies"] or "-", "cell"),
                             para(rec["Assignee"] or "-", "cell")])
            w = [7 * mm, 60 * mm, 17 * mm, 23 * mm, 33 * mm, 30 * mm]
            story.append(grid(rows, w))
        else:
            story += [bullet(strip_bullet(l)) for l in tasks_text.splitlines() if l.strip()]

    # ── 3. Effort ────────────────────────────────────────
    if (effort_text or "").strip():
        n += 1
        story += heading(n, "Effort Estimation")
        if effort_df is not None and not effort_df.empty:
            df = effort_df.fillna("")
            cols = ["Name", "Hours", "Rate", "Total Cost", "Complexity", "Contingency",
                    "Final Cost", "Assigned Role"]
            for col in cols:
                if col not in df.columns:
                    df[col] = ""
            heads = ["Task", "Hours", "Rate", "Total cost", "Complexity", "Contingency",
                     "Final cost", "Role"]
            rows = [[Paragraph(h, S["cellhead"]) for h in heads]]
            for _, r in df.iterrows():
                rows.append([para(r[c] or "-", "cell") for c in cols])
            w = [30 * mm, 12 * mm, 17 * mm, 19 * mm, 22 * mm, 24 * mm, 19 * mm, 27 * mm]
            story.append(grid(rows, w))
            notes = non_field_lines(effort_text, EFFORT_LABELS)
            if notes:
                story += [Paragraph("Assumptions and notes", S["h2"])]
                story += [bullet(x) for x in notes]
        else:
            story += [bullet(strip_bullet(l)) for l in effort_text.splitlines() if l.strip()]

    # ── 4. Risk analysis ─────────────────────────────────
    if (risks or "").strip():
        n += 1
        story += heading(n, "Risk Analysis")
        for head, items in split_sections(risks):
            story.append(Paragraph(_p(head), S["h2"]))
            story += [bullet(it) for it in (items or ["Not specified"])]

    # ── page furniture ───────────────────────────────────
    class _Numbered(rl_canvas.Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._saved = []

        def showPage(self):
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved)
            for state in self._saved:
                self.__dict__.update(state)
                self._furniture(total)
                super().showPage()
            super().save()

        def _furniture(self, total):
            self.saveState()
            w, h = A4
            self.setStrokeColor(RULE)
            self.setLineWidth(0.5)
            self.line(20 * mm, 14 * mm, w - 20 * mm, 14 * mm)
            self.setFont("Helvetica", 8)
            self.setFillColor(MUTED)
            self.drawString(20 * mm, 9.5 * mm, _pdf_safe(info.get("title", "Project Report")))
            self.drawRightString(w - 20 * mm, 9.5 * mm, f"Page {self._pageNumber} of {total}")
            self.restoreState()

    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=18 * mm, bottomMargin=20 * mm,
                            title=_pdf_safe(info.get("title", "Project Report")),
                            author="AI PM Assistant")
    doc.build(story, canvasmaker=_Numbered)
    return out.getvalue()
