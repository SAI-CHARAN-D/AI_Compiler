"""Test script for validation and repair engine.

Generates CRM config, deliberately deletes a route, runs validation,
runs the repair engine to fix it, and asserts that the route is restored.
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
from backend.repair.repair_engine import repair


def run_test():
    ir = IR.example_crm()
    
    # 1. Generate full baseline config
    config = {
        "db": db_generator.generate(ir),
        "api": api_generator.generate(ir),
        "ui": ui_generator.generate(ir),
        "rbac": rbac_generator.generate(ir),
        "rules": rule_generator.generate(ir),
    }
    
    print("=== Step 1: Running Baseline Validation ===")
    initial_errors = validate(ir, config)
    print(f"Baseline error count: {len(initial_errors)}")
    for err in initial_errors:
        print(f"  - [{err['check']}] ({err['severity']}): {err['detail']} -> target: {err['target']}")
    
    assert len(initial_errors) == 0, "Baseline configuration should have zero errors."
    print("Baseline validation PASSED with 0 errors.\n")
    
    # 2. Corrupt config: delete POST /api/interaction route
    print("=== Step 2: Deliberately Corrupting Config ===")
    target_route = "/api/interaction"
    target_method = "POST"
    
    original_routes = config["api"]["routes"]
    corrupted_routes = [
        r for r in original_routes
        if not (r.get("route") == target_route and r.get("method") == target_method)
    ]
    config["api"]["routes"] = corrupted_routes
    print(f"Deleted route: {target_method} {target_route}")
    print(f"Route count before: {len(original_routes)}, after: {len(corrupted_routes)}")
    
    # 3. Validate corrupted config
    print("\n=== Step 3: Running Validation on Corrupted Config ===")
    corrupt_errors = validate(ir, config)
    print(f"Corrupted config error count: {len(corrupt_errors)}")
    for err in corrupt_errors:
        print(f"  - [{err['check']}] ({err['severity']}): {err['detail']} -> target: {err['target']}")
        
    assert len(corrupt_errors) > 0, "Corrupted config must return errors."
    
    # 4. Repair corrupted config
    print("\n=== Step 4: Running Repair Engine ===")
    repaired_config, repairs_applied, remaining_errors = repair(ir, config, corrupt_errors)
    
    print(f"Repairs applied: {repairs_applied}")
    print(f"Remaining errors: {len(remaining_errors)}")
    for err in remaining_errors:
        print(f"  - [{err['check']}] ({err['severity']}): {err['detail']}")
        
    # 5. Assertions
    # Check if the route is restored
    restored_routes = repaired_config["api"]["routes"]
    restored = any(
        r.get("route") == target_route and r.get("method") == target_method
        for r in restored_routes
    )
    
    print(f"\nRoute {target_method} {target_route} restored? {restored}")
    assert restored, "Repair failed: deleted route was not restored."
    assert len(remaining_errors) == 0, "Repair failed: remaining errors exist."
    print("\nValidation and Repair test PASSED successfully!")


if __name__ == "__main__":
    run_test()
