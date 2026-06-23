"""Test script for compilation reports, coverage, and metrics modules.

Runs the complete reporting pipeline on the CRM domain and prints the JSON report.
"""

import json
from backend.core.ir import IR
from backend.generators import (
    db_generator,
    api_generator,
    ui_generator,
    rbac_generator,
    rule_generator,
)
from backend.validators.validator import validate
from backend.core.traceability import attach_traceability
from backend.reports.coverage import generate_coverage_report
from backend.reports.metrics import CompilationMetrics
from backend.reports.compile_report import generate_compile_report


def run_test():
    ir = IR.example_crm()
    
    # Define test requirements and assumptions
    requirements = [
        "Agents manage customer interactions.",
        "Sales agents can only see their own assigned customers.",
        "A CRM dashboard displays key metrics.",
        "System must authenticate all API calls."  # Intentionally missing from artifacts to test coverage
    ]
    
    assumptions = [
        "System assumes standard MySQL database.",
        "System assumes standard REST endpoints."
    ]
    
    # 1. Generate config
    config = {
        "db": db_generator.generate(ir),
        "api": api_generator.generate(ir),
        "ui": ui_generator.generate(ir),
        "rbac": rbac_generator.generate(ir),
        "rules": rule_generator.generate(ir),
    }
    
    # 2. Run validator
    errors = validate(ir, config)
    
    # 3. Attach traceability
    traceability = attach_traceability(config, requirements, assumptions)
    
    # 4. Generate coverage report
    coverage = generate_coverage_report(requirements, traceability)
    
    # 5. Populate dummy metrics
    metrics = CompilationMetrics(
        latency_ms=1250,
        ai_calls=0,  # Not wired to AI yet
        input_tokens=0,
        output_tokens=0,
        est_cost_usd=0.00,
        retries=0,
        failure_type=None
    )
    
    # 6. Generate final compile report
    report = generate_compile_report(
        domain=ir.domain,
        config=config,
        validation_errors=errors,
        repairs_applied=[],
        coverage_report=coverage,
        metrics=metrics,
        status="success"
    )
    
    print("=== Compiled Summary Report ===")
    print(json.dumps(report, indent=2))
    
    # Assertions
    assert report["counts"]["tables"] == 3
    assert report["counts"]["routes"] == 15
    assert report["counts"]["pages"] == 4
    assert report["coverage"]["requirements"] == 4
    assert len(report["coverage"]["missing"]) == 2
    assert "System must authenticate all API calls." in report["coverage"]["missing"]
    
    print("\nReporting and Traceability test PASSED successfully!")


if __name__ == "__main__":
    run_test()
