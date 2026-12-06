# Runtime modes (Phase 1)

## Local development (default)
No environment variable is required. The app uses Ollama at `http://localhost:11434`.
Start Ollama and run the app as usual:
```bash
streamlit run app.py
```

## Cloud demo mode (foundation only)
Set `AIPM_MODE=demo` before starting Streamlit. In this mode, local Ollama calls are blocked
intentionally so a cloud deployment never tries to call the developer's `localhost`.
The full sample-data demo workflow has **not yet been implemented** in this phase.

Windows PowerShell:
```powershell
$env:AIPM_MODE="demo"
streamlit run app.py
```

Windows Command Prompt:
```cmd
set AIPM_MODE=demo
streamlit run app.py
```

Do not deploy this phase as a finished public demo yet. Authentication, database persistence,
sample workflow behavior, data handling, and UI navigation still need further work.
