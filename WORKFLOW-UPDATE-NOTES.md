# AI PM Assistant — Workflow update

## What's changed
- Replaced the old multi-tab interface with a Project Workspace.
- Workflow: Meeting Analysis → Task & Project Planner → Effort Estimation & Risk Analysis → Excel/PDF export.
- Meeting output feeds task generation; reviewed tasks feed effort estimation and risk analysis.
- Added a sample meeting transcript button using `sample_data/verbale_meet assitant.txt`.
- Removed Knowledge Hub, generic Your Assistant, and Competitive Analysis from the app navigation.
- Kept ITSM Data Analyst as a separate sidebar tool.
- Kept the existing local Ollama background-service approach; no manual `ollama run` command is required.
- Simplified Settings to the Ollama model selector.

## Validation performed
- Python syntax compilation: passed.
- Existing automated tests: 9 passed.
- Local interactive Streamlit + Ollama end-to-end test: must be performed on the user's Windows PC.

## Important
This update is intended for local testing first. Do not deploy publicly until authentication, database handling, and cloud/demo mode have had a separate security review.
