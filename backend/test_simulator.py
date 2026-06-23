"""Test runner for Simulator Executor.

Generates CRM configurations, runs the simulator against the local temporary MySQL database,
and asserts that DDL load, data seeding, and rule evaluations pass.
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
from backend.simulator import executor


def run_test():
    ir = IR.example_crm()
    
    # 1. Generate config
    config = {
        "db": db_generator.generate(ir),
        "api": api_generator.generate(ir),
        "ui": ui_generator.generate(ir),
        "rbac": rbac_generator.generate(ir),
        "rules": rule_generator.generate(ir),
    }
    
    print("=== Step 1: Running Simulator Proof ===")
    result = executor.prove(config)
    
    print("Simulation result:")
    print(json.dumps(result, indent=2))
    
    # Assertions
    assert result["status"] == "PASS", f"Simulation failed with errors: {result['errors']}"
    assert len(result["errors"]) == 0, "Errors should be empty on passing check."
    
    print("\nSimulator Proof verification PASSED successfully!")


if __name__ == "__main__":
    run_test()
