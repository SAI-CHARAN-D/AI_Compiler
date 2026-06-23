"""Validator module for the AI Compiler.

Runs five integrity checks on the generated configurations against the IR.
"""

import re
from backend.core.ir import IR

FK_REGEX = re.compile(r'FOREIGN KEY\s*\(([^)]+)\)\s*REFERENCES\s*([a-zA-Z0-9_]+)\s*\(([^)]+)\)', re.IGNORECASE)


def validate(ir: IR, config: dict) -> list[dict]:
    """Runs exactly five validation checks on the config and returns a list of errors."""
    errors = []

    # Helper: get all API routes
    api_routes = config.get("api", {}).get("routes", [])
    route_set = {(r.get("method", "").upper(), r.get("route", "")) for r in api_routes}

    # Helper: get all DB tables
    db_tables = config.get("db", {}).get("tables", [])
    db_tables_set = {t.lower() for t in db_tables}

    # Helper: get all RBAC roles
    rbac_roles = config.get("rbac", {}).get("roles", [])
    rbac_roles_set = {r.lower() for r in rbac_roles}

    # Helper: entity fields map from IR
    entity_fields_map = {}
    for entity in ir.entities:
        entity_fields_map[entity.name.lower()] = {f.name.lower() for f in entity.fields}

    # 1. ui_to_api: every page.api_calls references a route that exists
    ui_pages = config.get("ui", {}).get("pages", [])
    for page in ui_pages:
        page_name = page.get("name", "Unknown Page")
        for api_call in page.get("api_calls", []):
            method = api_call.get("method", "").upper()
            url = api_call.get("url", "")
            
            # Simple route match: compare method and URL
            if (method, url) not in route_set:
                errors.append({
                    "check": "ui_to_api",
                    "severity": "error",
                    "detail": f"Page '{page_name}' calls missing API: {method} {url}",
                    "target": page_name
                })

    # 2. api_to_db: every route.table references a table that exists
    for route in api_routes:
        route_path = route.get("route", "")
        method = route.get("method", "")
        table = route.get("table", "")
        if table and table.lower() not in db_tables_set:
            errors.append({
                "check": "api_to_db",
                "severity": "error",
                "detail": f"Route '{method} {route_path}' references missing table '{table}'",
                "target": f"{method} {route_path}"
            })

    # 3. permissions: every permission.role exists in roles
    rbac_perms = config.get("rbac", {}).get("permissions", [])
    for perm in rbac_perms:
        role = perm.get("role", "")
        if role and role.lower() not in rbac_roles_set:
            errors.append({
                "check": "permissions",
                "severity": "error",
                "detail": f"Permission for resource '{perm.get('resource')}' references missing role '{role}'",
                "target": role
            })

    # 4. foreign_keys: every FK constraint points to a real entity+field
    db_sql = config.get("db", {}).get("sql", "")
    for line in db_sql.split("\n"):
        match = FK_REGEX.search(line)
        if match:
            fk_field = match.group(1).strip()
            target_table = match.group(2).strip()
            target_field = match.group(3).strip()

            target_table_lower = target_table.lower()
            if target_table_lower not in db_tables_set:
                errors.append({
                    "check": "foreign_keys",
                    "severity": "error",
                    "detail": f"Foreign Key constraint references missing table '{target_table}'",
                    "target": line.strip()
                })
            else:
                if target_table_lower in entity_fields_map:
                    if target_field.lower() not in entity_fields_map[target_table_lower]:
                        errors.append({
                            "check": "foreign_keys",
                            "severity": "error",
                            "detail": f"Foreign Key constraint references missing field '{target_field}' on table '{target_table}'",
                            "target": line.strip()
                        })

    # 5. traceability: every artifact has an origin tag
    # Check top-level DB config
    db_config = config.get("db", {})
    if "origin" not in db_config or not db_config["origin"]:
        errors.append({
            "check": "traceability",
            "severity": "warning",
            "detail": "Database configuration is missing traceability 'origin' tag",
            "target": "db"
        })

    # Check each route
    for idx, route in enumerate(api_routes):
        route_str = f"{route.get('method')} {route.get('route')}"
        if "origin" not in route or not route["origin"]:
            errors.append({
                "check": "traceability",
                "severity": "warning",
                "detail": f"Route '{route_str}' is missing traceability 'origin' tag",
                "target": f"api.routes[{idx}]"
            })

    # Check each page
    for idx, page in enumerate(ui_pages):
        page_name = page.get("name", f"page_{idx}")
        if "origin" not in page or not page["origin"]:
            errors.append({
                "check": "traceability",
                "severity": "warning",
                "detail": f"Page '{page_name}' is missing traceability 'origin' tag",
                "target": f"ui.pages[{idx}]"
            })

    # Check each permission
    for idx, perm in enumerate(rbac_perms):
        perm_str = f"{perm.get('role')}:{perm.get('action')}:{perm.get('resource')}"
        if "origin" not in perm or not perm["origin"]:
            errors.append({
                "check": "traceability",
                "severity": "warning",
                "detail": f"Permission '{perm_str}' is missing traceability 'origin' tag",
                "target": f"rbac.permissions[{idx}]"
            })

    # Check each rule
    rules_list = config.get("rules", {}).get("rules", [])
    for idx, rule in enumerate(rules_list):
        rule_str = f"{rule.get('subject')}:{rule.get('action')}:{rule.get('object')}"
        if "origin" not in rule or not rule["origin"]:
            errors.append({
                "check": "traceability",
                "severity": "warning",
                "detail": f"Rule '{rule_str}' is missing traceability 'origin' tag",
                "target": f"rules.rules[{idx}]"
            })

    return errors
