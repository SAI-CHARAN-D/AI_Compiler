"""Test runner for all five AI Compiler generators.

Runs db_generator, api_generator, ui_generator, rbac_generator, and rule_generator
against both the CRM and Recipe Sharing IR domains and prints their outputs.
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


def run_tests():
    domains = {
        "CRM Domain": IR.example_crm(),
        "Recipes Domain": IR.example_recipes(),
    }
    
    generators = {
        "DB Generator": db_generator,
        "API Generator": api_generator,
        "UI Generator": ui_generator,
        "RBAC Generator": rbac_generator,
        "Rule Generator": rule_generator,
    }
    
    for domain_name, ir in domains.items():
        print("=" * 80)
        print(f" TESTING GENERATORS ON: {domain_name.upper()} ")
        print("=" * 80)
        
        for gen_name, gen_module in generators.items():
            print(f"\n--- {gen_name} Output ---")
            output = gen_module.generate(ir)
            print(json.dumps(output, indent=2))
            print("-" * 40)
        print("\n" + "=" * 80 + "\n")


if __name__ == "__main__":
    run_tests()
