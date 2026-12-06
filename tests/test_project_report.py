from io import BytesIO

import pandas as pd
from openpyxl import load_workbook

from project_report import build_excel, build_pdf, split_sections, split_action_item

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
INFO = {"title": "Project Report", "generated": "01 December 2026", "model": "mistral",
        "user": "tester", "status": [("Meeting Analysis", "Confirmed")]}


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


def test_pdf_builds_with_special_characters_and_missing_sections():
    tasks = pd.DataFrame([{"Name": "A & B <fix> ✓", "Description": "Cost 100 € — “quoted”",
                           "Priority": "High", "Type": "Bug", "Dependencies": "", "Assignee": "Davide"}])
    pdf = build_pdf(INFO, MEETING, tasks, "x", pd.DataFrame(), "", RISKS)
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000
    assert build_pdf(INFO, "", pd.DataFrame(), "", pd.DataFrame(), "", "").startswith(b"%PDF")


def test_section_and_action_item_parsing():
    sections = dict(split_sections(MEETING, ["List of participants", "Date & time of call",
                                             "Summary of call", "Decisions Made", "Action Items"]))
    assert sections["Action Items"][0] == "Fix refresh-token handling — Davide"
    assert split_action_item("Fix it — Davide") == ("Fix it", "Davide")
    assert split_action_item("No owner here") == ("No owner here", "")
