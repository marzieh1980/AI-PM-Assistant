"""Task extraction using the shared Ollama client."""
from llm_client import generate


def extract_tasks(text: str, model_name: str = "mistral") -> str:
    if not text or not text.strip():
        raise ValueError("Provide meeting notes or project context before generating tasks.")

    prompt = f"""You are an experienced IT project manager.
Extract actionable project tasks ONLY from the supplied information. Do not invent
owners, dates, dependencies, scope, or technical details. If an item is unknown,
write \"Not specified\".

For each task include:
- Name
- Description
- Priority (High/Medium/Low)
- Type (Feature/Bug/Improvement/Other)
- Dependencies
- Assignee (only when supported by the source)

Use this exact format for every task:
TASK 1:
• Name:
• Description:
• Priority:
• Type:
• Dependencies:
• Assignee:

Continue numbering tasks sequentially. Return readable text, not JSON or a table.

SOURCE INFORMATION:
{text}
"""
    return generate(prompt, model_name=model_name, temperature=0.2, timeout=180)
