"""Intent Extractor module for the AI Compiler.

Extracts application domain and atomic requirements from a natural-language prompt.
"""

from typing import Dict, Any
from backend.llm.client import call_json

SYSTEM_PROMPT = (
    "You are the Intent Extractor module of an AI Compiler. "
    "Your job is to analyze the user's natural-language application description and extract:\n"
    "1. The application domain (e.g. 'Task Manager', 'Hospital Scheduling').\n"
    "2. A list of atomic functional and non-functional requirements.\n"
    "Return only valid JSON conforming strictly to the requested schema."
)

SCHEMA_HINT = """{
  "domain": "string (general name or category of the application)",
  "requirements": [
    {
      "id": "string (unique identifier like REQ-001, REQ-002, etc.)",
      "text": "string (clear, atomic capability description)"
    }
  ]
}"""


def extract(prompt: str) -> Dict[str, Any]:
    """Extracts domain and atomic requirements from the user's description prompt."""
    parsed, _, _ = call_json(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=f"Extract intent for the following application description:\n\n{prompt}",
        schema_hint=SCHEMA_HINT
    )
    return parsed
