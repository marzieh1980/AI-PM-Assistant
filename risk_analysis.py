from llm_client import generate



# -------------------------
# READ FILE CONTENT (.txt and .docx)
# -------------------------
def read_uploaded_file(uploaded_file):
    """Read content from .txt or .docx files"""
    file_extension = uploaded_file.name.split('.')[-1].lower()

    if file_extension == "txt":
        content = uploaded_file.read().decode("utf-8")
        return content

    elif file_extension == "docx":
        try:
            from docx import Document
            doc = Document(uploaded_file)
            content = "\n".join([paragraph.text for paragraph in doc.paragraphs])
            return content
        except ImportError:
            return "❌ Error: python-docx library not installed. Please install it with: pip install python-docx"

    else:
        return f"❌ Unsupported file format: {file_extension}. Please use .txt or .docx"


def analyze_risk(user_input, model_name="mistral"):
    """Analyze project risks using the configured local LLM."""
    full_prompt = f"""You are an experienced IT project risk analyst.
Analyze only the project information supplied. Clearly separate facts from assumptions.
Identify:
- Key risks (Low / Medium / High)
- Business impact
- Dependencies
- Certainties and uncertainties
- Positive and negative scenarios
- Mitigation actions
- Assumptions

Project:
{user_input}

Use concise professional language and clear headings."""
    try:
        return generate(full_prompt, model_name=model_name, temperature=0.3, timeout=180)
    except Exception as exc:
        return f"Unable to generate risk analysis: {exc}"

