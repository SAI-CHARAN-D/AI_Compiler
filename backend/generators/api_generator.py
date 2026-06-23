"""API Generator module.

Generates list of CRUD and custom rule-derived routes along with guards
derived from RBAC permissions and conditions.
"""

from backend.core.ir import IR


def generate(ir: IR) -> dict:
    """Generates CRUD and custom API endpoints based on the IR metadata."""
    routes = []
    crud_actions = {"create", "read", "update", "delete", "manage"}
    entity_names = {e.name for e in ir.entities}
    
    for entity in ir.entities:
        name_lower = entity.name.lower()
        
        # Find PK field
        pk_field = "id"
        for f in entity.fields:
            if "PK" in [c.upper() for c in f.constraints]:
                pk_field = f.name
                break
                
        # Action map: action_name -> (method, path_suffix, requires_id)
        actions = {
            "create": ("POST", "", False),
            "read_list": ("GET", "", False),
            "read_detail": ("GET", f"/{{{pk_field}}}", True),
            "update": ("PUT", f"/{{{pk_field}}}", True),
            "delete": ("DELETE", f"/{{{pk_field}}}", True),
        }
        
        for act_key, (method, suffix, is_detail) in actions.items():
            perm_action = "read" if act_key.startswith("read") else act_key
            
            guards = []
            for perm in ir.permissions:
                if perm.resource == entity.name and (perm.action == perm_action or perm.action == "manage"):
                    rule_conds = []
                    for rule in ir.rules:
                        if rule.subject == perm.role and rule.action == perm_action and rule.object == entity.name:
                            rule_conds.append(rule.condition)
                    
                    if rule_conds:
                        conds_str = " AND ".join(rule_conds)
                        guards.append(f"{perm.role} IF ({conds_str})")
                    else:
                        guards.append(perm.role)
            
            guard_str = " OR ".join(guards) if guards else "DenyAll"
            
            routes.append({
                "route": f"/api/{name_lower}{suffix}",
                "method": method,
                "table": entity.name,
                "guard": guard_str,
                "origin": "api_generator"
            })
            
    # Generate routes for custom actions found in rules/permissions that are not standard CRUD
    custom_actions = set()
    for perm in ir.permissions:
        if perm.action not in crud_actions:
            custom_actions.add((perm.resource, perm.action))
    for rule in ir.rules:
        if rule.action not in crud_actions:
            custom_actions.add((rule.object, rule.action))
            
    for resource, action in sorted(custom_actions):
        if resource in entity_names:
            guards = []
            for perm in ir.permissions:
                if perm.resource == resource and (perm.action == action or perm.action == "manage"):
                    rule_conds = []
                    for rule in ir.rules:
                        if rule.subject == perm.role and rule.action == action and rule.object == resource:
                            rule_conds.append(rule.condition)
                    if rule_conds:
                        conds_str = " AND ".join(rule_conds)
                        guards.append(f"{perm.role} IF ({conds_str})")
                    else:
                        guards.append(perm.role)
                        
            guard_str = " OR ".join(guards) if guards else "DenyAll"
            
            routes.append({
                "route": f"/api/{resource.lower()}/{action}",
                "method": "POST",
                "table": resource,
                "guard": guard_str,
                "origin": "api_generator"
            })
            
    return {"routes": routes}


if __name__ == "__main__":
    import json

    print("=========================================")
    print("TESTING api_generator WITH CRM DOMAIN")
    print("=========================================")
    crm_output = generate(IR.example_crm())
    print(json.dumps(crm_output, indent=2))

    print("\n=========================================")
    print("TESTING api_generator WITH RECIPES DOMAIN")
    print("=========================================")
    recipes_output = generate(IR.example_recipes())
    print(json.dumps(recipes_output, indent=2))
