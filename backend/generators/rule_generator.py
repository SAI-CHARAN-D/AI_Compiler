"""Rule Generator module.

Generates business logic validations, linking each condition to its
corresponding REST route where enforcement should happen.
"""

from backend.core.ir import IR


def resolve_routes(rule, ir_entities) -> list:
    """Helper function to map a rule to the HTTP routes where it needs enforcement."""
    object_lower = rule.object.lower()
    pk_field = "id"
    for entity in ir_entities:
        if entity.name == rule.object:
            for f in entity.fields:
                if "PK" in [c.upper() for c in f.constraints]:
                    pk_field = f.name
                    break
            break
    
    act = rule.action.lower()
    if act == "create":
        return [f"POST /api/{object_lower}"]
    elif act == "read":
        return [f"GET /api/{object_lower}", f"GET /api/{object_lower}/{{{pk_field}}}"]
    elif act == "update":
        return [f"PUT /api/{object_lower}/{{{pk_field}}}"]
    elif act == "delete":
        return [f"DELETE /api/{object_lower}/{{{pk_field}}}"]
    else:
        return [f"POST /api/{object_lower}/{act}"]


def generate(ir: IR) -> dict:
    """Generates lists of rules mapped to their enforcement routes."""
    rules_output = []
    
    for rule in ir.rules:
        routes = resolve_routes(rule, ir.entities)
        rules_output.append({
            "subject": rule.subject,
            "action": rule.action,
            "object": rule.object,
            "condition": rule.condition,
            "enforced_at": routes,
            "origin": "rule_generator"
        })
        
    return {"rules": rules_output}


if __name__ == "__main__":
    import json

    print("=========================================")
    print("TESTING rule_generator WITH CRM DOMAIN")
    print("=========================================")
    crm_output = generate(IR.example_crm())
    print(json.dumps(crm_output, indent=2))

    print("\n=========================================")
    print("TESTING rule_generator WITH RECIPES DOMAIN")
    print("=========================================")
    recipes_output = generate(IR.example_recipes())
    print(json.dumps(recipes_output, indent=2))
