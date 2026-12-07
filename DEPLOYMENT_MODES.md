# Runtime modes

## Local development (default)

No provider API key is required locally. Set `AIPM_MODE=local` or leave it unset. The app uses Ollama at `http://localhost:11434/api/generate` or the configured `OLLAMA_URL`.

```powershell
$env:AIPM_MODE="local"
streamlit run app.py
```

## Streamlit Community Cloud demo

Set `AIPM_MODE=demo` in Streamlit Community Cloud application environment settings or secrets. Demo mode exclusively uses Groq with `openai/gpt-oss-20b`; it does not call localhost Ollama.

In Streamlit Community Cloud, open **App settings → Secrets** and add:

```toml
AIPM_MODE = "demo"
GROQ_API_KEY = "your-real-groq-key"
AIPM_PERSISTENCE = "false"
```

Never commit the real key. The key should be created and maintained in the Groq account; AI-PM-Assistant will never activate a paid plan or billing change.

Groq Free limits and provider outages are surfaced in the app. HTTP 429 responses explain that the demo limit has been reached and ask the user to wait. The app also applies an in-session limit of 12 AI generations per 15 minutes and document limits for the public meeting workflow.
