# AI PM Assistant

Streamlit application for a local PM workflow, powered by Ollama.

## Main functions

- **Project Workspace:** meeting analysis, task generation and review, effort estimation, risk analysis, and combined Excel/PDF export.
- **ITSM Data Analyst:** CSV/XLSX/XLS ingestion, KPI calculations, charts, and PowerPoint report export.
- **Settings:** local Ollama model selection.
- **Local account and persistence:** SQLite database.

## Recommended Windows launch: Docker Desktop

Use Docker on Windows when Smart App Control blocks native Python extension modules. Python, Pandas, NumPy, Matplotlib, and the other libraries run inside a Linux container; Smart App Control remains enabled.

1. Install and start Docker Desktop for Windows (WSL 2 backend).
2. Close the Windows Ollama app from its tray icon (Quit/Exit). Do not delete its model folder.
3. Open PowerShell in this project folder.
4. Run `.\RUN-APP-Docker.ps1` (or `powershell -NoProfile -ExecutionPolicy Bypass -File .\RUN-APP-Docker.ps1` if PowerShell blocks the script).
5. Open <http://localhost:8501>.

The launcher mounts the existing `%USERPROFILE%\.ollama` model folder into the Ollama container, so existing models can be reused. The Ollama container is configured to use the NVIDIA GPU when Docker Desktop/WSL 2 exposes it. The app database is stored in `data/aipm_data.db`.

To stop the app, run `.\STOP-APP-Docker.ps1`. Do not use `docker compose down -v` and do not delete `%USERPROFILE%\.ollama` or `data`.

See `DOCKER-SETUP-ITALIANO.txt` for detailed Windows instructions.

## Dependencies

Runtime versions are pinned in `requirements.txt` for Python 3.11. The ITSM reporting features intentionally retain Pandas, NumPy, Matplotlib, OpenPyXL, xlrd, and python-pptx; they are not removed to work around the Windows policy.

## Important configuration

- `OLLAMA_URL`: Ollama generation endpoint. Defaults to `http://localhost:11434/api/generate`; Docker Compose points it to the Ollama service.
- `AIPM_DB_PATH`: optional SQLite database path. Defaults to `aipm_data.db` in the project directory.
- `AIPM_MODE`: `local` by default; `demo` uses Groq exclusively and never calls local Ollama.
- `GROQ_API_KEY`: required only in `demo` mode. Configure it in Streamlit Secrets or the deployment environment; never commit it.
- Demo Groq model: `openai/gpt-oss-20b`. No paid plan or billing activation is performed.

Do not publish the local app or expose the Ollama API to the public internet without a separate security review.
