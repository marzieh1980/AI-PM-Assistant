FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./requirements.txt
RUN python -m pip install --upgrade pip && \
    python -m pip install --only-binary=:all: -r requirements.txt

COPY . .
RUN mkdir -p /app/data && \
    python -c "import streamlit, requests, docx, pandas, numpy, matplotlib, openpyxl, xlrd, reportlab, pptx; import itsm_agent, meeting_analysis, risk_analysis, task_extraction, effort_estimation, storage"

EXPOSE 8501
CMD ["python", "-m", "streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501"]
