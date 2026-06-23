"""Traceability module for the AI Compiler.

Maps generated configuration artifacts back to original requirements or
system-level assumptions, providing a clear audit log.
"""

from typing import List, Dict, Optional, Any


def attach_traceability(
    config: Dict[str, Any],
    requirements: List[str],
    assumptions: List[str]
) -> List[Dict[str, Any]]:
    """Builds a list of traceability entries mapping generated artifacts back to requirements/assumptions."""
    traceability_entries = []

    def find_match(artifact_name: str) -> tuple[Optional[str], Optional[str], float]:
        clean_name = artifact_name.lower().replace("_", " ").replace("-", " ")
        
        # Check requirements first
        for req in requirements:
            req_lower = req.lower()
            if clean_name in req_lower:
                return req, None, 0.95
            
            # Substring checks for words
            words = clean_name.split()
            for word in words:
                if len(word) > 3 and word in req_lower:
                    return req, None, 0.85

        # Check assumptions
        for ass in assumptions:
            ass_lower = ass.lower()
            if clean_name in ass_lower:
                return None, ass, 0.90
            words = clean_name.split()
            for word in words:
                if len(word) > 3 and word in ass_lower:
                    return None, ass, 0.80

        # Fallback mappings
        if requirements:
            return requirements[0], None, 0.50
        if assumptions:
            return None, assumptions[0], 0.50
        return None, None, 0.0

    # Process DB tables
    db_tables = config.get("db", {}).get("tables", [])
    for table in db_tables:
        req, ass, conf = find_match(table)
        traceability_entries.append({
            "artifact": f"table:{table}",
            "origin_requirement": req,
            "origin_assumption": ass,
            "confidence": conf
        })

    # Process API routes
    api_routes = config.get("api", {}).get("routes", [])
    for r in api_routes:
        route_str = f"{r.get('method')} {r.get('route')}"
        req, ass, conf = find_match(f"{r.get('table')} {r.get('method')}")
        traceability_entries.append({
            "artifact": f"route:{route_str}",
            "origin_requirement": req,
            "origin_assumption": ass,
            "confidence": conf
        })

    # Process UI pages
    ui_pages = config.get("ui", {}).get("pages", [])
    for page in ui_pages:
        page_name = page.get("name", "")
        entity = page.get("entity", "") or ""
        req, ass, conf = find_match(f"{page_name} {entity}")
        traceability_entries.append({
            "artifact": f"page:{page_name}",
            "origin_requirement": req,
            "origin_assumption": ass,
            "confidence": conf
        })

    # Process permissions
    rbac_perms = config.get("rbac", {}).get("permissions", [])
    for perm in rbac_perms:
        perm_str = f"{perm.get('role')}:{perm.get('action')}:{perm.get('resource')}"
        req, ass, conf = find_match(f"{perm.get('role')} {perm.get('resource')} {perm.get('action')}")
        traceability_entries.append({
            "artifact": f"permission:{perm_str}",
            "origin_requirement": req,
            "origin_assumption": ass,
            "confidence": conf
        })

    # Process rules
    rules_list = config.get("rules", {}).get("rules", [])
    for rule in rules_list:
        rule_str = f"{rule.get('subject')}:{rule.get('action')}:{rule.get('object')}"
        req, ass, conf = find_match(f"{rule.get('subject')} {rule.get('object')} {rule.get('condition')}")
        traceability_entries.append({
            "artifact": f"rule:{rule_str}",
            "origin_requirement": req,
            "origin_assumption": ass,
            "confidence": conf
        })

    return traceability_entries
