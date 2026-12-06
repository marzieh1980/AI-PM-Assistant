"""Runtime mode configuration for AI-PM-Assistant.

AIPM_MODE=local (default): use Ollama on the user's machine.
AIPM_MODE=demo: disable local-only model calls; cloud demo workflows will use
explicit sample/demo processing implemented in the UI layer.
"""
import os

VALID_MODES = {"local", "demo"}

def get_runtime_mode() -> str:
    mode = os.getenv("AIPM_MODE", "local").strip().lower()
    return mode if mode in VALID_MODES else "local"

def is_demo_mode() -> bool:
    return get_runtime_mode() == "demo"
