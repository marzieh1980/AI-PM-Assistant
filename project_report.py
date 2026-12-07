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


def split_sections_raw(text: str, known_headings: list[str] | None = None) -> list[tuple[str, list[str]]]:
    """Like split_sections, but items keep their raw text (indentation, list markers).

    The indentation is what tells a risk's detail line apart from a new risk.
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
        indent = len(raw) - len(raw.lstrip())
        lowered = plain.lower().rstrip(":").strip()
        head = None
        rest = ""
        for k in known:
            if lowered.startswith(k) and not is_marked:
                head = plain[: len(k)].strip()
                rest = plain[len(k):].lstrip(" :").strip()
                break
        if head is None and not is_marked and indent < 2:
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
            current_items.append(raw)
    flush()
    return sections


def split_sections(text: str, known_headings: list[str] | None = None) -> list[tuple[str, list[str]]]:
    """Split free-form model text into [(heading, [items])].

    A heading is a known heading, a markdown '#' line, a whole-line bold line,
    or a short line without list marker that ends with ':'. Everything else is
    an item. Text before the first heading is kept under 'General'.
    """
    out = []
    for head, items in split_sections_raw(text, known_headings):
        plain = [strip_bullet(i) for i in items]
        out.append((head, [x for x in plain if x]))
    return out


def split_action_item(item: str) -> tuple[str, str]:
    """'Task — Owner' -> (task, owner). Owner is '' when it cannot be split."""
    parts = re.split(r"\s+[—–-]\s+", item.strip())
    if len(parts) >= 2:
        return " - ".join(parts[:-1]).strip(), parts[-1].strip()
    return item.strip(), ""


_NOTE_LABEL = re.compile(r"^(?:assumptions?(?:\s+and\s+notes?)?|notes?)\s*:\s*", re.I)


def non_field_lines(text: str, labels: list[str]) -> list[str]:
    """Lines of `text` that are not 'Label: value' task fields or 'TASK n:' markers.

    Used to keep things like the effort assumptions note, which the table parser
    would otherwise drop. A leading 'Assumptions:' / 'Notes:' label is removed
    (the report already has its own "Assumptions and notes" heading), and lines
    that were only such a label are dropped.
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
        plain = _NOTE_LABEL.sub("", plain).strip()
        if plain:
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
# REPORT DRAFT (editable text -> PDF)
#
# The PDF is built from a small Markdown-like draft, so what the person reviews
# and edits in the app is exactly what ends up in the PDF:
#   # Title            ## Section            ### Subsection
#   - bullet           **bold**              | table | rows |
#   Prepared by: Name
# ──────────────────────────────────────────────────────────
_LEVELS = ("low", "medium", "high")


def _md_cell(value) -> str:
    text = re.sub(r"\s+", " ", str(value if value is not None else "")).replace("|", "/").strip()
    return text or "-"


def _md_table(headers: list[str], rows: list[list]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for r in rows:
        lines.append("| " + " | ".join(_md_cell(c) for c in r) + " |")
    return lines


def _md_bullet(item: str) -> str:
    m = re.match(r"^([^:]{2,60}):\s+(.+)$", item)
    return f"- **{m.group(1)}:** {m.group(2)}" if m else f"- {item}"


def _extract_level(text: str) -> tuple[str, str]:
    """Find a Low/Medium/High level in one risk line -> (level, text without it)."""
    patterns = [  # (regex, what replaces the match)
        (r"[\(\[]\s*(?:(?:risk\s*)?(?:level|severity|rating)\s*[:=\-]\s*)?(low|medium|high)\b[^)\]]*[\)\]]", " "),
        (r"\b(?:risk\s*)?(?:level|severity|rating)\s*[:=\-–]\s*(low|medium|high)\b", " "),
        (r"^\s*(low|medium|high)\b(?:\s*risk)?\s*[:\-–—]\s*", ""),
        (r"\s[–—-]\s+(low|medium|high)\b(?:\s+risk)?\s*(?::|[–—-])?\s*", ": "),
    ]
    for pat, joiner in patterns:
        m = re.search(pat, text, re.I)
        if m:
            rest = f"{text[:m.start()]}{joiner}{text[m.end():]}"
            rest = re.sub(r"\s+([:,.;])", r"\1", rest)
            return m.group(1).capitalize(), re.sub(r"\s{2,}", " ", rest).strip(" :-–—")
    return "", text.strip()


def _join_details(current: str, extra: str) -> str:
    if not current:
        return extra
    return f"{current} {extra}" if current.rstrip()[-1:] in ".!?" else f"{current}; {extra}"


def _split_name_details(text: str) -> tuple[str, str]:
    m = re.match(r"^(.{3,90}?)\s*(?::\s+|\s[–—-]\s+)(.+)$", text)
    name, details = (m.group(1).strip(), m.group(2).strip()) if m else (text.strip(), "")
    if details and re.fullmatch(r"(?:risk\s*)?#?\d+", name, re.I):
        name, details = details, ""  # "Risk 1: the real title" -> the title is the name
        name, details = _split_name_details(name) if ": " in name else (name, "")
    return name.strip(" :"), details


def parse_key_risks(raw_items: list[str]) -> list[tuple[str, str, str]]:
    """Free-form 'Key risks' lines -> [(risk, level, details)].

    Understands pipe tables, 'Risk (High): details' lines and indented detail
    lines that belong to the risk above them.
    """
    rows: list[list[str]] = []
    for raw in raw_items:
        stripped = raw.strip()
        if stripped.startswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if all(re.fullmatch(r":?-+:?", c) or not c for c in cells):
                continue  # separator row
            level = next((c.capitalize() for c in cells if c.lower() in _LEVELS), "")
            others = [strip_bullet(c) for c in cells if c and c.lower() not in _LEVELS]
            if not others:
                continue
            if not rows and re.search(r"\brisk|description|level|impact", " ".join(others).lower()) \
                    and len(others) >= 2 and not level:
                continue  # header row of the model's own table
            details = ""
            for part in others[1:]:
                details = _join_details(details, part)
            rows.append([others[0], level, details])
            continue
        text = strip_bullet(raw)
        if not text:
            continue
        indent = len(raw) - len(raw.lstrip())
        if indent >= 2 and rows:
            rows[-1][2] = _join_details(rows[-1][2], text)
            continue
        level, rest = _extract_level(text)
        name, details = _split_name_details(rest)
        rows.append([name, level, details])
    return [(r[0], r[1], r[2]) for r in rows if r[0]]


def build_report_draft(prepared_by: str, meeting: str, tasks_df: pd.DataFrame, tasks_text: str,
                       effort_df: pd.DataFrame, effort_text: str, risks: str) -> str:
    """Complete, editable report text built from the workflow outputs."""
    lines = ["# Project Report"]
    if (prepared_by or "").strip():
        lines += ["", f"Prepared by: {prepared_by.strip()}"]
    n = 0

    # 1. Meeting summary (the action items live in the Action Planning table)
    meeting_sections = [(h, it) for h, it in split_sections(meeting, MEETING_HEADINGS)
                        if "action" not in h.lower()]
    if meeting_sections:
        n += 1
        lines += ["", f"## {n}. Meeting Summary"]
        for head, items in meeting_sections:
            lines += ["", f"### {head}"] + [_md_bullet(i) for i in (items or ["Not specified"])]

    # 2. Action planning
    if (tasks_text or "").strip():
        n += 1
        lines += ["", f"## {n}. Action Planning", ""]
        if tasks_df is not None and not tasks_df.empty:
            df = tasks_df.fillna("")
            for col in TASK_LABELS:
                if col not in df.columns:
                    df[col] = ""
            rows = [[i, r["Name"], r["Description"], r["Priority"], r["Type"], r["Dependencies"], r["Assignee"]]
                    for i, (_, r) in enumerate(df.iterrows(), start=1)]
            lines += _md_table(["#", "Task", "Description", "Priority", "Type", "Dependencies", "Assignee"], rows)
        else:
            lines += [_md_bullet(strip_bullet(l)) for l in tasks_text.splitlines() if strip_bullet(l)]

    # 3. Effort estimation
    if (effort_text or "").strip():
        n += 1
        lines += ["", f"## {n}. Effort Estimation", ""]
        if effort_df is not None and not effort_df.empty:
            df = effort_df.fillna("")
            cols = ["Name", "Hours", "Rate", "Total Cost", "Complexity", "Contingency", "Final Cost", "Assigned Role"]
            for col in cols:
                if col not in df.columns:
                    df[col] = ""
            heads = ["Task", "Hours", "Rate", "Total cost", "Complexity", "Contingency", "Final cost", "Role"]
            lines += _md_table(heads, [[r[c] for c in cols] for _, r in df.iterrows()])
            notes = non_field_lines(effort_text, EFFORT_LABELS)
            if notes:
                lines += ["", "### Assumptions and notes"] + [_md_bullet(x) for x in notes]
        else:
            lines += [_md_bullet(strip_bullet(l)) for l in effort_text.splitlines() if strip_bullet(l)]

    # 4. Risk analysis
    if (risks or "").strip():
        n += 1
        lines += ["", f"## {n}. Risk Analysis"]
        for head, raw_items in split_sections_raw(risks):
            clean = [strip_bullet(i) for i in raw_items if strip_bullet(i)]
            head = re.sub(r"\s*\(\s*low\s*/\s*medium\s*/\s*high\s*\)", "", head, flags=re.I).strip()
            lines += ["", f"### {head}", ""]
            parsed = parse_key_risks(raw_items) if re.search(r"key\s+risk", head, re.I) else []
            has_levels = any(lv for _, lv, _ in parsed)
            has_details = any(d for _, _, d in parsed)
            if parsed and (has_levels or has_details):
                if has_levels:
                    lines += _md_table(["Risk", "Level", "Details"], [[a, b, c] for a, b, c in parsed])
                else:
                    lines += _md_table(["Risk", "Details"], [[a, c] for a, _, c in parsed])
            else:
                lines += [_md_bullet(i) for i in (clean or ["Not specified"])]
    return "\n".join(lines).strip() + "\n"


# ──────────────────────────────────────────────────────────
# PDF (rendered from the draft)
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


def _inline(text: str) -> str:
    """Escape for reportlab and turn **bold** into <b>."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(_pdf_safe(text)))


def parse_draft(draft: str) -> list[tuple]:
    """Draft text -> blocks: title / meta / subtitle / h1 / h2 / bullet / para / table."""
    blocks: list[tuple] = []
    lines = (draft or "").splitlines()
    i = 0
    seen_title = False
    seen_heading = False
    while i < len(lines):
        s = lines[i].strip()
        if not s:
            i += 1
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) or not c for c in cells) or not any(cells):
                    rows.append(cells)
                i += 1
            if rows:
                width = max(len(r) for r in rows)
                blocks.append(("table", [r + [""] * (width - len(r)) for r in rows]))
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            level, text = len(m.group(1)), m.group(2).strip()
            if level == 1 and not seen_title:
                blocks.append(("title", text))
                seen_title = True
            else:
                seen_heading = True
                blocks.append(("h1" if level <= 2 else "h2", text))
        elif re.match(r"^[-*•]\s+", s):
            blocks.append(("bullet", re.sub(r"^[-*•]\s+", "", s)))
        else:
            mp = re.match(r"^prepared by\s*:\s*(.*)$", s, re.I)
            if mp:
                if mp.group(1).strip():
                    blocks.append(("meta", "Prepared by", mp.group(1).strip()))
            else:
                blocks.append(("para" if seen_heading or not seen_title else "subtitle", s))
        i += 1
    return blocks


def build_pdf(draft: str) -> bytes:
    """Professional project report rendered from the (reviewed) draft text."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ACCENT = colors.HexColor("#1F4E79")
    INK = colors.HexColor("#1F2937")
    MUTED = colors.HexColor("#6B7280")
    RULE = colors.HexColor("#D1D5DB")
    BAND = colors.HexColor("#F3F4F6")
    LEVEL_COLOR = {"high": "#B42318", "medium": "#B54708", "low": "#067647"}
    PAGE_W = A4[0] - 40 * mm

    S = {
        "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=26, leading=30,
                                textColor=ACCENT, spaceAfter=6),
        "subtitle": ParagraphStyle("subtitle", fontName="Helvetica", fontSize=11, leading=15,
                                   textColor=MUTED, spaceAfter=6),
        "meta": ParagraphStyle("meta", fontName="Helvetica", fontSize=10, leading=14,
                               textColor=INK, spaceAfter=8),
        "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=15, leading=19,
                             textColor=ACCENT, spaceBefore=16, spaceAfter=3, keepWithNext=1),
        "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11, leading=14,
                             textColor=INK, spaceBefore=10, spaceAfter=4, keepWithNext=1),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=14,
                               textColor=INK, spaceAfter=3),
        "bullet": ParagraphStyle("bullet", fontName="Helvetica", fontSize=9.5, leading=14,
                                 textColor=INK, leftIndent=12, bulletIndent=2, spaceAfter=2),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8.5, leading=11.5, textColor=INK),
        "cellhead": ParagraphStyle("cellhead", fontName="Helvetica-Bold", fontSize=8, leading=11,
                                   textColor=colors.white),
    }

    def column_widths(rows):
        """Fit columns to their content: never split a word, give long text the spare room."""
        pad = 10 + 4  # cell padding + safety
        ncols = len(rows[0])
        mins, ideals = [], []
        for c in range(ncols):
            words, full = [], []
            for r_i, r in enumerate(rows):
                text = _pdf_safe(re.sub(r"\*\*", "", r[c]))
                font = "Helvetica-Bold" if r_i == 0 else "Helvetica"
                size = 8 if r_i == 0 else 8.5
                words += [stringWidth(w, font, size) for w in text.split()] or [0]
                full.append(stringWidth(text, font, size))
            mins.append(max(words) + pad)
            ideals.append(max(full) + pad)
        total_min = sum(mins)
        if total_min >= PAGE_W:
            return [PAGE_W * m / total_min for m in mins]
        widths = list(mins)
        extra = PAGE_W - total_min
        # 1) short values (numbers, costs, names of a few words) get the room to stay on one line
        short = [c for c in range(ncols) if ideals[c] <= 78]
        need = sum(ideals[c] - mins[c] for c in short)
        if need > 0:
            take = min(need, extra)
            for c in short:
                widths[c] += (ideals[c] - mins[c]) * take / need
            extra -= take
        # 2) long text columns share what is left, in proportion to how much text they hold
        longer = [c for c in range(ncols) if c not in short]
        wants = {c: max(ideals[c] - mins[c], 0) for c in longer}
        want_sum = sum(wants.values())
        if extra > 0 and want_sum > 0:
            give = min(extra, want_sum)
            for c in longer:
                widths[c] += wants[c] * give / want_sum
            extra -= give
        if extra > 0:  # everything already fits: spread the remainder evenly
            widths = [w + extra / ncols for w in widths]
        return widths

    def table(rows):
        widths = column_widths(rows)
        data = []
        for r_i, r in enumerate(rows):
            line = []
            for c_i, cell in enumerate(r):
                if r_i == 0:
                    line.append(Paragraph(_inline(cell), S["cellhead"]))
                elif rows[0][c_i].strip().lower() == "level" and cell.strip().lower() in LEVEL_COLOR:
                    colr = LEVEL_COLOR[cell.strip().lower()]
                    line.append(Paragraph(f'<font color="{colr}"><b>{_inline(cell)}</b></font>', S["cell"]))
                elif len(rows[0]) > 2 and rows[0][c_i].strip().lower() in ("task", "risk"):
                    line.append(Paragraph(f"<b>{_inline(cell)}</b>", S["cell"]))
                else:
                    line.append(Paragraph(_inline(cell), S["cell"]))
            data.append(line)
        t = Table(data, colWidths=widths, repeatRows=1)
        style = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
            ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ]
        style += [("BACKGROUND", (0, r), (-1, r), BAND) for r in range(2, len(data), 2)]
        t.setStyle(TableStyle(style))
        return t

    story = []
    title_text = "Project Report"
    title_rule_pending = False

    def close_title_block():
        nonlocal title_rule_pending
        if title_rule_pending:
            story.append(HRFlowable(width="100%", thickness=2, color=ACCENT, spaceBefore=2, spaceAfter=4))
            title_rule_pending = False

    for block in parse_draft(draft):
        kind = block[0]
        if kind not in ("meta", "subtitle"):
            close_title_block()
        if kind == "title":
            title_text = block[1]
            story += [Paragraph(_inline(block[1]), S["title"])]
            title_rule_pending = True
        elif kind == "subtitle":
            story += [Paragraph(_inline(block[1]), S["subtitle"])]
        elif kind == "meta":
            story += [Paragraph(f"<font color='#6B7280'>{_inline(block[1])}:</font> <b>{_inline(block[2])}</b>", S["meta"])]
        elif kind == "h1":
            rule = HRFlowable(width="100%", thickness=0.8, color=ACCENT, spaceBefore=0, spaceAfter=6)
            rule.keepWithNext = 1
            story += [Paragraph(_inline(block[1]), S["h1"]), rule]
        elif kind == "h2":
            story += [Paragraph(_inline(block[1]), S["h2"])]
        elif kind == "bullet":
            story += [Paragraph(_inline(block[1]), S["bullet"], bulletText="\u2022")]
        elif kind == "table":
            story += [table(block[1]), Spacer(1, 4)]
        else:
            story += [Paragraph(_inline(block[1]), S["body"])]
    close_title_block()
    if not story:
        story = [Paragraph("Project Report", S["title"])]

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
            w, _ = A4
            self.setStrokeColor(RULE)
            self.setLineWidth(0.5)
            self.line(20 * mm, 14 * mm, w - 20 * mm, 14 * mm)
            self.setFont("Helvetica", 8)
            self.setFillColor(MUTED)
            self.drawString(20 * mm, 9.5 * mm, _pdf_safe(title_text))
            self.drawRightString(w - 20 * mm, 9.5 * mm, f"Page {self._pageNumber} of {total}")
            self.restoreState()

    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=18 * mm, bottomMargin=20 * mm,
                            title=_pdf_safe(title_text), author="")
    doc.build(story, canvasmaker=_Numbered)
    return out.getvalue()
