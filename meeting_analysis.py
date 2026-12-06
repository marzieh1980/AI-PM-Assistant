"""Meeting input reader and summarizer.

Supported formats: .txt and .docx. Meeting content is never fabricated:
invalid model output raises an explicit error for the UI to display.
"""
from io import BytesIO
from pathlib import Path
from llm_client import generate

def read_uploaded_file(uploaded_file) -> str:
    name = getattr(uploaded_file, "name", "")
    suffix = Path(name).suffix.lower()
    raw = uploaded_file.read()
    if suffix == ".txt":
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("The TXT file is not valid UTF-8 text.") from exc
    elif suffix == ".docx":
        try:
            from docx import Document
            document = Document(BytesIO(raw))
            content = "\n".join(p.text for p in document.paragraphs if p.text.strip())
            # Include table contents because meeting notes are often stored in tables.
            for table in document.tables:
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if cells:
                        content += "\n" + " | ".join(cells)
        except ImportError as exc:
            raise RuntimeError("DOCX support requires python-docx. Install project requirements.") from exc
        except Exception as exc:
            raise ValueError(f"Unable to read DOCX file: {exc}") from exc
    else:
        raise ValueError("Unsupported file type. Please upload a .txt or .docx file.")

    content = content.strip()
    if not content:
        raise ValueError("The uploaded meeting file is empty or contains no readable text.")
    return content

def clean_meeting_text(text: str) -> str:
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and "]" in line:
            continue
        if line:
            lines.append(line)
    return "\n".join(lines)

def summarize_meeting(text: str, model_name: str = "mistral") -> str:
    cleaned = clean_meeting_text(text)
    if not cleaned:
        raise ValueError("No meeting text is available to summarize.")

    prompt = f"""You are an IT project meeting analyst.
Extract information ONLY from the supplied meeting notes. Do not invent names,
dates, decisions, owners, commitments, or facts. If information is missing, write
"Not specified in the meeting notes".

Return the result in this exact structure:

List of participants:
- ...

Date & time of call:
- ...

Summary of call:
- ...

Decisions Made:
- ...

Action Items:
- Task — Owner (write "Owner not specified" when absent)

Keep the output concise but informative. Output in English.

MEETING NOTES:
{cleaned}
"""
    result = generate(prompt, model_name=model_name, temperature=0.2, timeout=180)
    required = [
        "List of participants:",
        "Date & time of call:",
        "Summary of call:",
        "Decisions Made:",
        "Action Items:",
    ]
    missing = [heading for heading in required if heading.lower() not in result.lower()]
    if missing:
        raise RuntimeError(
            "The model response did not follow the required meeting report structure. "
            "No report was generated. Missing sections: " + ", ".join(missing)
        )
    return result
