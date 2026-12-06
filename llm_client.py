"""Shared local LLM client.

The local Ollama endpoint is intentionally unavailable in demo mode.
This prevents a cloud deployment from accidentally trying to call localhost.
"""
import os
import requests
from runtime_config import is_demo_mode

# Can target local Ollama or the Ollama service in Docker Compose.
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")

class LocalLLMUnavailable(RuntimeError):
    pass

def generate(prompt: str, model_name: str = "mistral", temperature: float = 0.2,
             timeout: int = 120) -> str:
    if is_demo_mode():
        raise LocalLLMUnavailable(
            "AI inference is disabled in Cloud Demo mode. "
            "Use the guided sample workflow; local Ollama is available in Local mode."
        )
    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": model_name,
                "prompt": prompt,
                "temperature": temperature,
                "stream": False,
            },
            timeout=timeout,
        )
        response.raise_for_status()
        payload = response.json()
        answer = payload.get("response")
        if not isinstance(answer, str) or not answer.strip():
            raise RuntimeError("Ollama returned an empty or unexpected response.")
        return answer.strip()
    except requests.exceptions.ConnectionError as exc:
        raise LocalLLMUnavailable(
            "Ollama is not running. Start Ollama and verify that port 11434 is available."
        ) from exc
    except requests.exceptions.Timeout as exc:
        raise LocalLLMUnavailable("Ollama did not respond before the timeout.") from exc
