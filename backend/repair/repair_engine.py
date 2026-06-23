"""Repair Engine module for the AI Compiler.

Enables targeted auto-repair of validation errors by type, re-running the
validator once after repairs are applied.
"""

import copy
import re
from backend.core.ir import IR
from backend.validators.validator import validate


def repair(ir: IR, config: dict, errors: list[dict]) -> tuple[dict, list[str], list[dict]]:
    """Fixes config errors by type and re-runs validation once, returning the final config and results."""
    repaired_config = copy.deepcopy(config)
    repairs_applied = []

    entity_map = {e.name.lower(): e for e in ir.entities}
    entity_original_case = {e.name.lower(): e.name for e in ir.entities}

    for err in errors:
        check_type = err.get("check")
        detail = err.get("detail", "")
        target = err.get("target", "")

        if check_type == "ui_to_api":
            # Extract method and url from detail
            # Detail: "Page '{page_name}' calls missing API: {method} {url}"
            parts = detail.split("calls missing API: ")
            if len(parts) == 2:
                call_info = parts[1].strip()
                method_url = call_info.split(" ", 1)
                if len(method_url) == 2:
                    method, url = method_url
                    method = method.upper()
                    
                    # Deduce table name
                    url_clean = url.replace("/api/", "").split("/")[0]
                    table_name = entity_original_case.get(url_clean.lower(), url_clean.capitalize())
                    
                    new_route = {
                        "route": url,
                        "method": method,
                        "table": table_name,
                        "guard": "DenyAll",
                        "origin": "repaired_by_engine"
                    }
                    if "api" not in repaired_config:
                        repaired_config["api"] = {"routes": []}
                    if "routes" not in repaired_config["api"]:
                        repaired_config["api"]["routes"] = []
                    
                    exists = any(
                        r.get("route") == url and r.get("method") == method 
                        for r in repaired_config["api"]["routes"]
                    )
                    if not exists:
                        repaired_config["api"]["routes"].append(new_route)
                        repairs_applied.append(f"Added missing API route: {method} {url} for table {table_name}")

        elif check_type == "api_to_db":
            # Detail: "Route '{method} {route_path}' references missing table '{table}'"
            parts = detail.split("references missing table '")
            if len(parts) == 2:
                missing_table = parts[1].rstrip("'")
                
                if missing_table.lower() in entity_map:
                    ent = entity_map[missing_table.lower()]
                    col_defs = []
                    for field in ent.fields:
                        db_type = "VARCHAR(255)"
                        t = field.type.lower()
                        if t == "integer":
                            db_type = "INT"
                        elif t == "float":
                            db_type = "DOUBLE"
                        elif t == "boolean":
                            db_type = "BOOLEAN"
                        elif t == "text":
                            db_type = "TEXT"
                        
                        col_spec = f"    {field.name} {db_type}"
                        if "PK" in [c.upper() for c in field.constraints]:
                            col_spec += " PRIMARY KEY"
                            if t == "integer":
                                col_spec += " AUTO_INCREMENT"
                        col_defs.append(col_spec)
                    
                    table_ddl = f"CREATE TABLE {ent.name} (\n" + ",\n".join(col_defs) + "\n);"
                else:
                    table_ddl = f"CREATE TABLE {missing_table} (\n    id INT PRIMARY KEY AUTO_INCREMENT\n);"
                
                if "db" not in repaired_config:
                    repaired_config["db"] = {"tables": [], "sql": "", "origin": "repaired_by_engine"}
                if "tables" not in repaired_config["db"]:
                    repaired_config["db"]["tables"] = []
                
                if missing_table not in repaired_config["db"]["tables"]:
                    repaired_config["db"]["tables"].append(missing_table)
                    old_sql = repaired_config["db"].get("sql", "")
                    repaired_config["db"]["sql"] = table_ddl + "\n\n" + old_sql
                    repairs_applied.append(f"Added missing table: {missing_table} to database config")

        elif check_type == "permissions":
            # Target is the missing role name
            missing_role = target
            if "rbac" not in repaired_config:
                repaired_config["rbac"] = {"roles": [], "permissions": []}
            if "roles" not in repaired_config["rbac"]:
                repaired_config["rbac"]["roles"] = []
            
            if missing_role not in repaired_config["rbac"]["roles"]:
                repaired_config["rbac"]["roles"].append(missing_role)
                repairs_applied.append(f"Added missing role: {missing_role} to rbac roles")

        elif check_type == "foreign_keys":
            # Target: the line containing the invalid FK constraint
            sql_content = repaired_config.get("db", {}).get("sql", "")
            lines = sql_content.split("\n")
            new_lines = []
            removed_line = ""
            for line in lines:
                if target in line:
                    removed_line = line.strip()
                    continue
                new_lines.append(line)
            
            sql_fixed = "\n".join(new_lines)
            sql_fixed = re.sub(r',\s*\n\s*\)', r'\n)', sql_fixed)
            
            repaired_config["db"]["sql"] = sql_fixed
            repairs_applied.append(f"Removed invalid Foreign Key constraint: '{removed_line}'")

        elif check_type == "traceability":
            if target == "db":
                repaired_config["db"]["origin"] = "repaired_by_engine"
                repairs_applied.append("Attached missing origin tag to db config")
            elif target.startswith("api.routes["):
                idx = int(target.split("[")[1].split("]")[0])
                if "api" in repaired_config and "routes" in repaired_config["api"] and len(repaired_config["api"]["routes"]) > idx:
                    repaired_config["api"]["routes"][idx]["origin"] = "repaired_by_engine"
                    repairs_applied.append(f"Attached missing origin tag to api route at index {idx}")
            elif target.startswith("ui.pages["):
                idx = int(target.split("[")[1].split("]")[0])
                if "ui" in repaired_config and "pages" in repaired_config["ui"] and len(repaired_config["ui"]["pages"]) > idx:
                    repaired_config["ui"]["pages"][idx]["origin"] = "repaired_by_engine"
                    repairs_applied.append(f"Attached missing origin tag to ui page at index {idx}")
            elif target.startswith("rbac.permissions["):
                idx = int(target.split("[")[1].split("]")[0])
                if "rbac" in repaired_config and "permissions" in repaired_config["rbac"] and len(repaired_config["rbac"]["permissions"]) > idx:
                    repaired_config["rbac"]["permissions"][idx]["origin"] = "repaired_by_engine"
                    repairs_applied.append(f"Attached missing origin tag to permission at index {idx}")
            elif target.startswith("rules.rules["):
                idx = int(target.split("[")[1].split("]")[0])
                if "rules" in repaired_config and "rules" in repaired_config["rules"] and len(repaired_config["rules"]["rules"]) > idx:
                    repaired_config["rules"]["rules"][idx]["origin"] = "repaired_by_engine"
                    repairs_applied.append(f"Attached missing origin tag to rule at index {idx}")

    remaining_errors = validate(ir, repaired_config)
    return repaired_config, repairs_applied, remaining_errors
