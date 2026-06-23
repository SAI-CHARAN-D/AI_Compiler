"""IR Builder module for the AI Compiler.

Assembles a validated Pydantic IR instance from intent and assumption engine outputs.
"""

from typing import List, Dict, Any
from backend.core.ir import IR
from backend.llm.client import call_json

SYSTEM_PROMPT = (
    "You are the IR Builder module of an AI Compiler. "
    "Your job is to translate the extracted requirements and assumptions of an application "
    "into a complete, syntactically and semantically valid Intermediate Representation (IR) JSON "
    "conforming strictly to the requested schema.\n"
    "CRITICAL CONSTRAINTS FOR INTEGRITY:\n"
    "1. Every entity must have at least one PK (primary key) field.\n"
    "2. Foreign key constraints must strictly point to existing entities and fields (e.g. 'FK->User.id').\n"
    "3. All relationships must reference existing entities, and if fk_field is specified, it must exist on one of them.\n"
    "4. All pages referencing entities must point to existing entities.\n"
    "5. All permission roles must map to roles defined in the roles list.\n"
    "6. Do not include placeholders or incomplete statements.\n"
    "7. All names of entities, fields, roles, and pages must be valid python identifiers (alphanumeric/underscore, starting with a letter or underscore, no spaces, e.g. 'SalesAgent' or 'sales_agent').\n"
    "Return only valid JSON conforming strictly to the requested schema."
)

SCHEMA_HINT = """{
  "domain": "string (the name of the application domain)",
  "entities": [
    {
      "name": "string (valid entity identifier starting with letter/underscore)",
      "fields": [
        {
          "name": "string (field/column name, valid identifier)",
          "type": "string (one of: string, integer, float, boolean, datetime, date, text, json, binary)",
          "constraints": ["string (list of: PK, NOT NULL, UNIQUE, FK->Entity.field)"]
        }
      ]
    }
  ],
  "relationships": [
    {
      "from_entity": "string (existing parent entity name)",
      "to_entity": "string (existing child entity name)",
      "kind": "string (one of: 1-1, 1-N, N-N)",
      "fk_field": "string or null (the foreign key field on the child or parent entity)"
    }
  ],
  "roles": [
    {
      "name": "string (valid role identifier, e.g. 'sales_agent')"
    }
  ],
  "permissions": [
    {
      "role": "string (existing role name)",
      "action": "string (action name like create, read, update, delete, manage, export)",
      "resource": "string (resource name, e.g. entity name)"
    }
  ],
  "pages": [
    {
      "name": "string (unique valid page identifier, e.g. 'dashboard_page')",
      "type": "string (one of: list, detail, form, dashboard)",
      "entity": "string or null (entity name if tied to an entity)"
    }
  ],
  "rules": [
    {
      "subject": "string (e.g. role name)",
      "action": "string (e.g. create, update)",
      "object": "string (e.g. entity name)",
      "condition": "string (boolean check expression, e.g. 'item.owner_id == user.id')"
    }
  ]
}"""


import re

def sanitize_identifiers(data: dict) -> dict:
    """Recursively cleans roles, entities, fields, and pages to ensure they are valid python identifiers."""
    def to_valid_id(s: str) -> str:
        if not s:
            return s
        # Replace spaces, hyphens, and slashes with underscores
        res = re.sub(r'[-\s\/]+', '_', s.strip())
        # Remove any other non-alphanumeric characters
        res = re.sub(r'[^a-zA-Z0-9_]', '', res)
        # Ensure it starts with a letter or underscore
        if res and not res[0].isalpha() and res[0] != '_':
            res = '_' + res
        return res

    # 1. Sanitize roles
    role_mapping = {}
    if "roles" in data and isinstance(data["roles"], list):
        for role in data["roles"]:
            if isinstance(role, dict) and "name" in role:
                old_name = role["name"]
                new_name = to_valid_id(old_name)
                role["name"] = new_name
                role_mapping[old_name] = new_name

    def map_role(r: str) -> str:
        if r in role_mapping:
            return role_mapping[r]
        return to_valid_id(r)

    # 2. Sanitize entities and fields
    entity_mapping = {}
    if "entities" in data and isinstance(data["entities"], list):
        for ent in data["entities"]:
            if isinstance(ent, dict) and "name" in ent:
                old_ent = ent["name"]
                new_ent = to_valid_id(old_ent)
                ent["name"] = new_ent
                entity_mapping[old_ent] = new_ent
                
                if "fields" in ent and isinstance(ent["fields"], list):
                    for field in ent["fields"]:
                        if isinstance(field, dict) and "name" in field:
                            field["name"] = to_valid_id(field["name"])
                        if isinstance(field, dict) and "constraints" in field and isinstance(field["constraints"], list):
                            new_consts = []
                            for c in field["constraints"]:
                                if c.startswith("FK->"):
                                    parts = c[4:].split(".")
                                    if len(parts) == 2:
                                        p_ent = entity_mapping.get(parts[0], to_valid_id(parts[0]))
                                        p_fld = to_valid_id(parts[1])
                                        new_consts.append(f"FK->{p_ent}.{p_fld}")
                                    else:
                                        new_consts.append(c)
                                else:
                                    new_consts.append(c)
                            field["constraints"] = new_consts

    # 3. Sanitize permissions
    if "permissions" in data and isinstance(data["permissions"], list):
        for perm in data["permissions"]:
            if isinstance(perm, dict):
                if "role" in perm:
                    perm["role"] = map_role(perm["role"])
                if "resource" in perm:
                    perm["resource"] = entity_mapping.get(perm["resource"], to_valid_id(perm["resource"]))

    # 4. Sanitize relationships
    # Build a lookup of entity -> set of field names for fk_field validation
    entity_fields: dict = {}
    if "entities" in data and isinstance(data["entities"], list):
        for ent in data["entities"]:
            if isinstance(ent, dict) and "name" in ent:
                ent_name = ent["name"]  # already sanitized above
                fields = ent.get("fields", [])
                entity_fields[ent_name] = {
                    to_valid_id(f["name"]) for f in fields
                    if isinstance(f, dict) and "name" in f
                }

    if "relationships" in data and isinstance(data["relationships"], list):
        for rel in data["relationships"]:
            if isinstance(rel, dict):
                if "from_entity" in rel:
                    rel["from_entity"] = entity_mapping.get(rel["from_entity"], to_valid_id(rel["from_entity"]))
                if "to_entity" in rel:
                    rel["to_entity"] = entity_mapping.get(rel["to_entity"], to_valid_id(rel["to_entity"]))
                if "fk_field" in rel and rel["fk_field"]:
                    sanitized_fk = to_valid_id(rel["fk_field"])
                    from_e = rel.get("from_entity", "")
                    to_e = rel.get("to_entity", "")
                    from_fields = entity_fields.get(from_e, set())
                    to_fields = entity_fields.get(to_e, set())
                    # Only keep fk_field if it actually exists on one of the entities
                    if sanitized_fk in from_fields or sanitized_fk in to_fields:
                        rel["fk_field"] = sanitized_fk
                    else:
                        rel["fk_field"] = None  # drop invalid fk_field silently

    # 5. Sanitize pages
    if "pages" in data and isinstance(data["pages"], list):
        for page in data["pages"]:
            if isinstance(page, dict):
                if "name" in page:
                    page["name"] = to_valid_id(page["name"])
                if "entity" in page and page["entity"]:
                    page["entity"] = entity_mapping.get(page["entity"], to_valid_id(page["entity"]))

    # 6. Sanitize rules
    if "rules" in data and isinstance(data["rules"], list):
        for rule in data["rules"]:
            if isinstance(rule, dict):
                if "subject" in rule:
                    rule["subject"] = map_role(rule["subject"])
                if "object" in rule:
                    rule["object"] = entity_mapping.get(rule["object"], to_valid_id(rule["object"]))
                if "condition" in rule and isinstance(rule["condition"], str):
                    cond = rule["condition"]
                    for old_ent, new_ent in entity_mapping.items():
                        if old_ent != new_ent:
                            cond = re.sub(r'\b' + re.escape(old_ent) + r'\b', new_ent, cond)
                    rule["condition"] = cond

    return data


def build_ir(domain: str, requirements: List[Dict[str, str]], assumptions: List[Dict[str, Any]]) -> IR:
    """Uses LLM client to structure requirements and assumptions into a valid IR object."""
    reqs_str = "\n".join([f"- [{r.get('id')}]: {r.get('text')}" for r in requirements])
    ass_str = "\n".join([f"- [{a.get('id')}]: {a.get('text')} (Confidence: {a.get('confidence')})" for a in assumptions])
    
    user_prompt = (
        f"Domain: {domain}\n\n"
        f"Requirements:\n{reqs_str}\n\n"
        f"Assumptions:\n{ass_str}\n\n"
        "Generate a complete, structurally complete IR JSON. Return ONLY the JSON."
    )

    parsed, _, _ = call_json(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema_hint=SCHEMA_HINT
    )
    
    # Clean model output to ensure valid python identifiers
    parsed = sanitize_identifiers(parsed)
    
    # Instantiate Pydantic IR to validate referential and structural integrity
    ir_obj = IR(**parsed)
    return ir_obj
