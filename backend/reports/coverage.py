"""Coverage report module.

Analyzes the degree of alignment between input requirements and generated
artifacts based on the traceability matrix.
"""


def generate_coverage_report(requirements: list[str], traceability_entries: list[dict]) -> dict:
    """Computes requirements coverage metrics from traceability logs."""
    total_reqs = len(requirements)
    if total_reqs == 0:
        return {
            "requirements": 0,
            "covered": 0,
            "coverage_pct": 100.0,
            "missing": []
        }

    # Find which requirements have at least one artifact referencing them
    covered_set = set()
    for entry in traceability_entries:
        req = entry.get("origin_requirement")
        if req:
            covered_set.add(req)

    covered_count = len(covered_set)
    coverage_pct = round((covered_count / total_reqs) * 100.0, 2)
    missing = [r for r in requirements if r not in covered_set]

    return {
        "requirements": total_reqs,
        "covered": covered_count,
        "coverage_pct": coverage_pct,
        "missing": missing
    }
