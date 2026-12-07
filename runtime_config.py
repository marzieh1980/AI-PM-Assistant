"""Runtime mode configuration for AI-PM-Assistant.

AIPM_MODE=local (default): use Ollama on the user's machine.
AIPM_MODE=demo: use Groq exclusively through GROQ_API_KEY, typically supplied
through Streamlit Secrets. Local Ollama is never contacted in demo mode.
"""
import os

VALID_MODES = {"local", "demo"}


def get_runtime_mode() -> str:
    mode = os.getenv("AIPM_MODE", "").strip().lower()
    if not mode:
        try:
            import streamlit as st

            mode = str(st.secrets.get("AIPM_MODE", "")).strip().lower()
        except Exception:
            mode = ""
    return mode if mode in VALID_MODES else "local"


def is_demo_mode() -> bool:
    return get_runtime_mode() == "demo"
