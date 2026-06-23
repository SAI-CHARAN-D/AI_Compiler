"""Assumption Engine module for the AI Compiler.

Infers system assumptions, roles, authorization schemes, and database defaults
conditioned on the application domain. Identifies requirement conflicts.
"""

from typing import Dict, Any, List
from backend.llm.client import call_json

SYSTEM_PROMPT = (
    "You are the Assumption Engine module of an AI Compiler. "
    "Analyze the provided requirements and application description to infer implicit "
    "system assumptions (e.g. roles, access rules, database defaults) and detect conflicts.\n"
    "CRITICAL CONSTRAINTS:\n"
    "1. Condition your assumptions explicitly on the detected application domain.\n"
    "2. DO NOT default to CRM concepts (e.g. Agents, Contacts, Customers) unless the domain is a CRM.\n"
    "3. Enforce realistic defaults (e.g. primary keys are auto-incrementing integers, "
    "creation timestamps are populated automatically, deleted records are soft-deleted or cascades).\n"
    "Return only valid JSON conforming strictly to the requested schema."
)

SCHEMA_HINT = """{
  "assumptions": [
    {
      "id": "string (unique identifier like ASM-001, ASM-002)",
      "text": "string (the inferred assumption description)",
      "confidence": 0.0 - 1.0 (float confidence score)",
      "reasoning": "string (reasoning justifying this assumption based on the domain)"
    }
  ],
  "conflicts": [
    {
      "id": "string (unique identifier like CON-001)",
      "between": ["string (list of requirement IDs like REQ-001, REQ-002 involved in conflict)"],
      "issue": "string (description of conflict or ambiguity)",
      "resolution": "string (how the compiler should resolve this issue)",
      "confidence": 0.0 - 1.0 (float confidence)"
    }
  ]
}"""


def infer(prompt: str, requirements: List[Dict[str, str]]) -> Dict[str, Any]:
    """Infers assumptions and conflict resolutions based on the domain prompt and extracted requirements."""
    reqs_str = "\n".join([f"- [{r.get('id')}]: {r.get('text')}" for r in requirements])
    user_prompt = (
        f"Application Prompt:\n{prompt}\n\n"
        f"Extracted Requirements:\n{reqs_str}"
    )
    
    parsed, _, _ = call_json(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema_hint=SCHEMA_HINT
    )
    return parsed
