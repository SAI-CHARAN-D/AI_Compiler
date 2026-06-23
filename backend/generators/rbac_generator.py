"""RBAC Generator module.

Processes Role and Permission configuration in the Intermediate Representation
and returns structured access control matrices.
"""

from backend.core.ir import IR


def generate(ir: IR) -> dict:
    """Generates RBAC roles and permissions matrices based on the IR."""
    roles = [role.name for role in ir.roles]
    permissions = []
    for perm in ir.permissions:
        permissions.append({
            "role": perm.role,
            "action": perm.action,
            "resource": perm.resource,
            "origin": "rbac_generator"
        })
    return {
        "roles": roles,
        "permissions": permissions
    }


if __name__ == "__main__":
    import json

    print("=========================================")
    print("TESTING rbac_generator WITH CRM DOMAIN")
    print("=========================================")
    crm_output = generate(IR.example_crm())
    print(json.dumps(crm_output, indent=2))

    print("\n=========================================")
    print("TESTING rbac_generator WITH RECIPES DOMAIN")
    print("=========================================")
    recipes_output = generate(IR.example_recipes())
    print(json.dumps(recipes_output, indent=2))
