"""Effort estimation using the shared Ollama client."""
from llm_client import generate


def estimate_effort(tasks_text: str, model_name: str = "mistral") -> str:
    if not tasks_text or not tasks_text.strip():
        raise ValueError("Provide reviewed tasks before estimating effort.")

    prompt = f"""You are an experienced IT project estimator.
Estimate effort for the reviewed tasks below. Do not claim estimates are facts.
State assumptions where information is missing. Use realistic indicative hourly
rates, clearly label the currency as EUR, and do not invent named people.

For each task include:
- Name
- Estimated Hours
- Rate (EUR/hour)
- Total Cost (EUR)
- Complexity (Low/Medium/High)
- Contingency (%)
- Final Cost (EUR)
- Assigned Role

Use this exact format for every task:
TASK:
• Name:
• Estimated Hours:
• Rate:
• Total Cost:
• Complexity:
• Contingency:
• Final Cost:
• Assigned Role:

Return readable text, not JSON or a table. Include a short assumptions note.

REVIEWED TASKS:
{tasks_text}
"""
    return generate(prompt, model_name=model_name, temperature=0.2, timeout=180)
