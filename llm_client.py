"""Shared LLM client for local Ollama and Cloud Demo Groq inference."""
import os

import requests

from runtime_config import is_demo_mode

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "openai/gpt-oss-20b"


class LocalLLMUnavailable(RuntimeError):
    pass


class CloudLLMUnavailable(RuntimeError):
    pass


class CloudLLMRateLimit(RuntimeError):
    pass


def _get_groq_api_key() -> str:
    """Read GROQ_API_KEY from environment or Streamlit Secrets."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if api_key:
        return api_key

    try:
        import streamlit as st

        if "GROQ_API_KEY" in st.secrets:
            return str(st.secrets["GROQ_API_KEY"]).strip()
        if "groq" in st.secrets and "api_key" in st.secrets["groq"]:
            return str(st.secrets["groq"]["api_key"]).strip()
    except Exception:
        pass
    return ""


def _generate_groq(prompt: str, temperature: float, timeout: int) -> str:
    api_key = _get_groq_api_key()
    if not api_key:
        raise CloudLLMUnavailable(
            "Cloud Demo is not configured: GROQ_API_KEY is missing from Streamlit Secrets."
        )

    try:
        response = requests.post(
            GROQ_CHAT_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": GROQ_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature,
                "max_tokens": 2000,
            },
            timeout=timeout,
        )
    except requests.exceptions.Timeout as exc:
        raise CloudLLMUnavailable(
            "Groq did not respond before the timeout. Please try again shortly."
        ) from exc
    except requests.exceptions.ConnectionError as exc:
        raise CloudLLMUnavailable(
            "Cannot reach the Groq AI service. Check your connection and try again."
        ) from exc

    if response.status_code == 429:
        raise CloudLLMRateLimit(
            "Groq Free limit reached. Please wait before generating another result; no upgrade or paid service will be activated."
        )
    if response.status_code in (401, 403):
        raise CloudLLMUnavailable(
            "Groq authentication failed. The application administrator must verify GROQ_API_KEY."
        )
    if response.status_code == 402:
        raise CloudLLMUnavailable(
            "Groq billing or quota access is currently unavailable. No upgrade or paid service has been activated."
        )

    try:
        response.raise_for_status()
    except requests.exceptions.HTTPError as exc:
        detail = ""
        try:
            detail = str(response.json().get("error", {}).get("message", "")).strip()
        except Exception:
            detail = response.text[:200].strip()
        if detail:
            raise CloudLLMUnavailable(
                f"Groq is temporarily unavailable (HTTP {response.status_code}: {detail}). Please try again shortly."
            ) from exc
        raise CloudLLMUnavailable(
            f"Groq is temporarily unavailable (HTTP {response.status_code}). Please try again shortly."
        ) from exc

    try:
        payload = response.json()
        answer = payload["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise CloudLLMUnavailable("Groq returned an empty or unexpected response.") from exc

    if not isinstance(answer, str) or not answer.strip():
        raise CloudLLMUnavailable("Groq returned an empty or unexpected response.")
    return answer.strip()


def generate(prompt: str, model_name: str = "mistral", temperature: float = 0.2,
             timeout: int = 120) -> str:
    if is_demo_mode():
        return _generate_groq(prompt, temperature=temperature, timeout=timeout)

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
