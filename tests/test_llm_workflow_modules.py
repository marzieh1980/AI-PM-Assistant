from unittest.mock import patch

import pytest

import task_extraction
import effort_estimation


def test_extract_tasks_uses_shared_llm_client_and_model():
    with patch("task_extraction.generate", return_value="TASK 1:\n• Name: Test") as mocked:
        result = task_extraction.extract_tasks("Meeting notes", "gemma3:4b")
    assert "TASK 1" in result
    assert mocked.call_args.kwargs["model_name"] == "gemma3:4b"
    assert "Meeting notes" in mocked.call_args.args[0]


def test_estimate_effort_uses_shared_llm_client_and_model():
    with patch("effort_estimation.generate", return_value="TASK:\n• Name: Test") as mocked:
        result = effort_estimation.estimate_effort("Reviewed task", "mistral")
    assert "TASK" in result
    assert mocked.call_args.kwargs["model_name"] == "mistral"
    assert "Reviewed task" in mocked.call_args.args[0]


@pytest.mark.parametrize("func", [task_extraction.extract_tasks, effort_estimation.estimate_effort])
def test_workflow_llm_functions_reject_empty_input(func):
    with pytest.raises(ValueError):
        func("   ")
