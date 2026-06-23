"""Metrics report module.

Tracks compiler performance metrics, token consumption, latency, and costs.
"""

from typing import Optional
from pydantic import BaseModel


class CompilationMetrics(BaseModel):
    """Execution performance metrics for a compilation run."""
    latency_ms: int = 0
    ai_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    est_cost_usd: float = 0.0
    retries: int = 0
    failure_type: Optional[str] = None
