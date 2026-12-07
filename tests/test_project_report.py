from io import BytesIO

import pandas as pd
from openpyxl import load_workbook

from project_report import (build_excel, build_pdf, build_report_draft, parse_draft, split_sections,
                            split_action_item)

MEETING = """List of participants:
- Elena (Project Manager)
- Davide (Backend Developer)

Date & time of call:
- 18 November 2026

Summary of call:
- Release readiness.

Decisions Made:
- Keep the December 9 target.

Action Items:
- Fix refresh-token handling — Davide
- Confirm redirect URL owner — Marta
"""
RISKS = """## Key risks
- Identity provider ownership unclear (High): redirect URL blocked.

## Mitigation actions
- Escalate to IT Security.
"""
def _sheet_rows(data: bytes, name: str):
    ws = load_workbook(BytesIO(data))[name]
    return [["" if c is None else str(c) for c in r] for r in ws.iter_rows(values_only=True)]


def test_excel_meeting_and_risk_sheets_are_populated():
    data = build_excel(MEETING, "", pd.DataFrame(), "", pd.DataFrame(), RISKS)
    meeting = _sheet_rows(data, "Meeting")
    flat = " ".join(" ".join(r) for r in meeting)
    for expected in ["List of participants", "Elena (Project Manager)", "18 November 2026",
                     "Decisions Made", "Keep the December 9 target.", "Action Items"]:
        assert expected in flat
    assert ["", "Fix refresh-token handling", "Davide"] in meeting[1:] or \
        ["Action Items", "Fix refresh-token handling", "Davide"] in meeting
    risks = " ".join(" ".join(r) for r in _sheet_rows(data, "Risks"))
    assert "Key risks" in risks and "Identity provider ownership unclear (High)" in risks
    assert "Escalate to IT Security." in risks


def test_excel_unstructured_text_is_still_kept_and_empty_sections_are_marked():
    data = build_excel("just a free text note\nsecond line", "", pd.DataFrame(), "", pd.DataFrame(), "")
    meeting = " ".join(" ".join(r) for r in _sheet_rows(data, "Meeting"))
    assert "just a free text note" in meeting and "second line" in meeting
    assert "Not completed" in " ".join(" ".join(r) for r in _sheet_rows(data, "Risks"))


TASKS_DF = pd.DataFrame([{"Name": "Fix refresh-token handling", "Description": "Handle expired tokens.",
                          "Priority": "High", "Type": "Bug", "Dependencies": "IdP access", "Assignee": "Davide"}])
EFFORT_DF = pd.DataFrame([{"Name": "Fix refresh-token handling", "Hours": "12", "Rate": "80 EUR/hour",
                           "Total Cost": "960 EUR", "Complexity": "Medium", "Contingency": "15%",
                           "Final Cost": "1104 EUR", "Assigned Role": "Backend Developer"}])
EFFORT_TXT = "TASK:\n- Name: Fix refresh-token handling\n\nAssumptions:\n- Rates are indicative.\n- Hours assume IdP access."
RISK_TXT = """**Key risks (Low / Medium / High):**
1. **Identity provider ownership unclear** (High): Redirect URL blocked.
   - Business impact: Release may slip.
2. **Layout fix depends on API** - Medium: May slip past November 24.

**Mitigation actions:**
- Escalate to IT Security.
"""


def _draft(prepared_by="", risks=RISK_TXT):
    return build_report_draft(prepared_by, MEETING, TASKS_DF, "x", EFFORT_DF, EFFORT_TXT, risks)


def test_draft_structure_matches_requested_layout():
    d = _draft()
    assert "## 1. Meeting Summary" in d and "## 2. Action Planning" in d
    assert "## 3. Effort Estimation" in d and "## 4. Risk Analysis" in d
    assert "Workflow step" not in d and "Meeting Analysis" not in d
    assert "Action Items" not in d and "Marta" not in d          # no separate action-items table
    for kept in ["List of participants", "Summary of call", "Decisions Made"]:
        assert kept in d
    assert "Generated" not in d and "AI model" not in d.lower() and "Tool" not in d


def test_draft_prepared_by_only_when_filled():
    assert "Prepared by" not in _draft("")
    assert "Prepared by: Anna Bianchi" in _draft("Anna Bianchi")


def test_draft_effort_notes_have_no_duplicate_assumptions_label():
    d = _draft()
    notes = d.split("### Assumptions and notes")[1].split("##")[0]
    assert "Rates are indicative." in notes and "Hours assume IdP access." in notes
    assert "Assumptions:" not in notes and "Assumptions" not in notes


def test_draft_key_risks_become_a_complete_table():
    d = _draft()
    assert "### Key risks\n" in d                      # '(Low / Medium / High)' removed from the title
    assert "| Risk | Level | Details |" in d
    assert "| Identity provider ownership unclear | High |" in d
    assert "| Layout fix depends on API | Medium | May slip past November 24. |" in d
    assert "Business impact: Release may slip." in d     # indented detail kept with its risk
    assert "### Mitigation actions" in d


def test_pdf_is_built_from_the_edited_draft_text():
    d = _draft("Anna Bianchi") + "\n## 5. Extra\n\n- user added line with € and ✓ and <b>\n"
    blocks = parse_draft(d)
    assert ("meta", "Prepared by", "Anna Bianchi") in blocks
    assert any(b[0] == "table" and b[1][0][0] == "Risk" for b in blocks)
    assert ("bullet", "user added line with € and ✓ and <b>") in blocks
    pdf = build_pdf(d)
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000


def test_pdf_handles_empty_and_ragged_drafts():
    assert build_pdf("").startswith(b"%PDF")
    ragged = "# T\n\n| a | b | c |\n|---|---|---|\n| 1 | 2 |\n| 1 | 2 | 3 | 4 |\n"
    assert build_pdf(ragged).startswith(b"%PDF")


def test_section_and_action_item_parsing():
    sections = dict(split_sections(MEETING, ["List of participants", "Date & time of call",
                                             "Summary of call", "Decisions Made", "Action Items"]))
    assert sections["Action Items"][0] == "Fix refresh-token handling — Davide"
    assert split_action_item("Fix it — Davide") == ("Fix it", "Davide")
    assert split_action_item("No owner here") == ("No owner here", "")
