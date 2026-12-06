import pandas as pd

from itsm_agent import calculate_report_data, normalize_priority, normalize_ticket_type


def test_normalize_ticket_type_and_priority_are_consistent():
    assert normalize_ticket_type("Incident") == "INC"
    assert normalize_ticket_type("inc") == "INC"
    assert normalize_ticket_type("Request") == "REQ"
    assert normalize_priority("P1 - Critical") == "P1"
    assert normalize_priority("p3 moderate") == "P3"


def test_calculate_report_data_handles_empty_and_zero_denominator():
    empty_df = pd.DataFrame(columns=[
        "Ticket_Type", "State", "Created_At", "Priority", "Assignment_Group"
    ])

    result = calculate_report_data(empty_df, pd.Timestamp("2024-01-01").date(), pd.Timestamp("2024-01-31").date())

    assert result["kpis"]["total_tickets"] == 0
    assert result["kpis"]["open_tickets"] == 0
    assert result["kpis"]["closed_tickets"] == 0
    assert result["kpis"]["open_ticket_rate"] == 0.0
    assert result["monthly_series"]["labels"] == []

    row = pd.DataFrame([
        {"Ticket_Type": "INC", "State": "Open", "Created_At": "2024-01-05", "Priority": "P2 - High", "Assignment_Group": "Service Desk"},
        {"Ticket_Type": "INC", "State": "Closed", "Created_At": "2024-01-15", "Priority": "P1 - Critical", "Assignment_Group": "Service Desk"},
    ])
    row["Created_At"] = pd.to_datetime(row["Created_At"])
    result = calculate_report_data(row, pd.Timestamp("2024-01-01").date(), pd.Timestamp("2024-01-31").date())
    assert result["kpis"]["total_tickets"] == 2
    assert result["kpis"]["open_tickets"] == 1
    assert result["kpis"]["closed_tickets"] == 1
    assert result["kpis"]["open_ticket_rate"] == 50.0
