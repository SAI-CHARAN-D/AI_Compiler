"""Compile Report module.

Aggregates all execution outputs, validation errors, repairs, coverage metrics,
and token/cost stats into a single comprehensive compile report.
"""

from backend.reports.metrics import CompilationMetrics


def generate_compile_report(
    domain: str,
    config: dict,
    validation_errors: list[dict],
    repairs_applied: list[str],
    coverage_report: dict,
    metrics: CompilationMetrics,
    status: str = "success"
) -> dict:
    """Aggregates all compiler outputs into a comprehensive summary report."""
    counts = {
        "tables": len(config.get("db", {}).get("tables", [])),
        "routes": len(config.get("api", {}).get("routes", [])),
        "pages": len(config.get("ui", {}).get("pages", [])),
        "permissions": len(config.get("rbac", {}).get("permissions", [])),
        "rules": len(config.get("rules", {}).get("rules", []))
    }

    metrics_dict = metrics.model_dump() if hasattr(metrics, "model_dump") else dict(metrics)

    return {
        "domain": domain,
        "status": status,
        "counts": counts,
        "validation_errors": validation_errors,
        "repairs": repairs_applied,
        "coverage": coverage_report,
        "metrics": metrics_dict
    }
