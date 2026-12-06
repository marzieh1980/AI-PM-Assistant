from pathlib import Path
from io import BytesIO

import itsm_agent


def test_sample_itsm_workbook_runs_through_report_and_pptx_export():
    sample = Path(__file__).parents[1] / "sample_data" / "ITSM_Tickets_100.xlsx"
    uploaded = BytesIO(sample.read_bytes())
    uploaded.name = sample.name

    df, warnings = itsm_agent.load_and_validate(uploaded)
    assert len(df) == 100
    assert warnings == []

    info = itsm_agent.dataset_info(df)
    report = itsm_agent.calculate_report_data(df, info["date_min"], info["date_max"])
    assert report["kpis"]["total_tickets"] == 100

    chart_functions = [
        lambda: itsm_agent.chart_monthly_open_by_type(report["chart_data"]),
        lambda: itsm_agent.chart_ticket_priorities_by_type(report["chart_data"]),
        lambda: itsm_agent.chart_assignment_group_distribution(report["chart_data"]),
        lambda: itsm_agent.chart_status_by_type(report["chart_data"], "INC"),
    ]
    for make_chart in chart_functions:
        fig = make_chart()
        assert len(itsm_agent.fig_to_png_bytes(fig)) > 1000

    filtered = report["filtered"]
    pptx = itsm_agent.build_pptx(
        itsm_agent.calculate_kpis(df, info["date_min"], info["date_max"]),
        f"{info['date_min']} -> {info['date_max']}",
        info,
        itsm_agent.chart_incidents_open_closed(filtered[filtered["Ticket_Type"] == "INC"].copy()),
        itsm_agent.chart_incidents_by_priority(filtered[filtered["Ticket_Type"] == "INC"].copy()),
        itsm_agent.chart_changes_open_closed(filtered[filtered["Ticket_Type"] == "CHG"].copy()),
    )
    assert pptx.startswith(b"PK")
    assert len(pptx) > 10000
