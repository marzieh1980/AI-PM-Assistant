from unittest.mock import patch, Mock
import os

import pytest

import llm_client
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


def test_demo_generate_uses_groq_fixed_model_and_environment_key():
    response = Mock()
    response.status_code = 200
    response.raise_for_status.return_value = None
    response.json.return_value = {"choices": [{"message": {"content": "Groq result"}}]}

    with patch.dict(os.environ, {"GROQ_API_KEY": "test-key", "AIPM_MODE": "demo"}, clear=False), \
         patch("llm_client.requests.post", return_value=response) as mocked:
        result = llm_client.generate("Test prompt")

    assert result == "Groq result"
    assert mocked.call_args.args[0] == llm_client.GROQ_CHAT_URL
    assert mocked.call_args.kwargs["headers"]["Authorization"] == "Bearer test-key"
    assert mocked.call_args.kwargs["json"]["model"] == "openai/gpt-oss-20b"


def test_demo_generate_missing_key_has_clear_error():
    with patch.dict(os.environ, {"AIPM_MODE": "demo"}, clear=False):
        os.environ.pop("GROQ_API_KEY", None)
        with pytest.raises(llm_client.CloudLLMUnavailable, match="GROQ_API_KEY"):
            llm_client.generate("Test prompt")


def test_demo_generate_rate_limit_has_clear_error():
    response = Mock()
    response.status_code = 429

    with patch.dict(os.environ, {"GROQ_API_KEY": "test-key", "AIPM_MODE": "demo"}, clear=False), \
         patch("llm_client.requests.post", return_value=response):
        with pytest.raises(llm_client.CloudLLMRateLimit, match="Groq Free limit reached"):
            llm_client.generate("Test prompt")


def test_local_generate_keeps_ollama_path():
    response = Mock()
    response.status_code = 200
    response.raise_for_status.return_value = None
    response.json.return_value = {"response": "Ollama result"}

    with patch.dict(os.environ, {"AIPM_MODE": "local"}, clear=False), \
         patch("llm_client.requests.post", return_value=response) as mocked:
        result = llm_client.generate("Test prompt", model_name="qwen3:8b")

    assert result == "Ollama result"
    assert mocked.call_args.kwargs["json"]["model"] == "qwen3:8b"
