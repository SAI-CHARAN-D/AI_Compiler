"""UI Generator module.

Generates user interface layouts, components, props, and API endpoint hooks
derived mechanically from Page and Entity specs.
"""

from backend.core.ir import IR


def generate(ir: IR) -> dict:
    """Generates components and page metadata including associated API calls based on the IR."""
    pages_output = []
    entity_map = {e.name: e for e in ir.entities}
    
    for page in ir.pages:
        components = []
        api_calls = []
        entity_name = page.entity
        name_lower = entity_name.lower() if entity_name else ""
        
        # Find PK
        pk_field = "id"
        if entity_name and entity_name in entity_map:
            for f in entity_map[entity_name].fields:
                if "PK" in [c.upper() for c in f.constraints]:
                    pk_field = f.name
                    break
        
        if page.type == "list":
            fields = [f.name for f in entity_map[entity_name].fields] if entity_name in entity_map else []
            components.append({
                "type": "Table",
                "props": {
                    "columns": fields,
                    "row_key": pk_field
                }
            })
            components.append({
                "type": "Button",
                "props": {
                    "label": f"Create New {entity_name}",
                    "action": "navigate_to_form"
                }
            })
            api_calls.append({
                "method": "GET",
                "url": f"/api/{name_lower}"
            })
            
        elif page.type == "detail":
            fields = [f.name for f in entity_map[entity_name].fields] if entity_name in entity_map else []
            components.append({
                "type": "Card",
                "props": {
                    "title": f"{entity_name} Details",
                    "fields": fields
                }
            })
            components.append({
                "type": "Button",
                "props": {
                    "label": f"Edit {entity_name}",
                    "action": "navigate_to_edit"
                }
            })
            components.append({
                "type": "Button",
                "props": {
                    "label": f"Delete {entity_name}",
                    "action": "delete_entity"
                }
            })
            api_calls.append({
                "method": "GET",
                "url": f"/api/{name_lower}/{{{pk_field}}}"
            })
            api_calls.append({
                "method": "DELETE",
                "url": f"/api/{name_lower}/{{{pk_field}}}"
            })
            
        elif page.type == "form":
            form_fields = []
            if entity_name in entity_map:
                for f in entity_map[entity_name].fields:
                    form_fields.append({
                        "name": f.name,
                        "type": "number" if f.type in ("integer", "float") else "text",
                        "required": "NOT NULL" in [c.upper() for c in f.constraints]
                    })
            components.append({
                "type": "Form",
                "props": {
                    "fields": form_fields
                }
            })
            components.append({
                "type": "Button",
                "props": {
                    "label": "Submit",
                    "action": "submit_form"
                }
            })
            api_calls.append({
                "method": "POST",
                "url": f"/api/{name_lower}"
            })
            api_calls.append({
                "method": "PUT",
                "url": f"/api/{name_lower}/{{{pk_field}}}"
            })
            
        elif page.type == "dashboard":
            links = []
            for other_page in ir.pages:
                if other_page.name != page.name:
                    links.append({
                        "page": other_page.name,
                        "label": f"Go to {other_page.name}"
                    })
            components.append({
                "type": "NavigationGrid",
                "props": {
                    "links": links
                }
            })
            for ent in ir.entities:
                components.append({
                    "type": "MetricCard",
                    "props": {
                        "title": f"Total {ent.name}s",
                        "entity": ent.name
                    }
                })
                api_calls.append({
                    "method": "GET",
                    "url": f"/api/{ent.name.lower()}"
                })
                
        pages_output.append({
            "name": page.name,
            "type": page.type,
            "entity": page.entity,
            "components": components,
            "api_calls": api_calls,
            "origin": "ui_generator"
        })
        
    return {"pages": pages_output}


if __name__ == "__main__":
    import json

    print("=========================================")
    print("TESTING ui_generator WITH CRM DOMAIN")
    print("=========================================")
    crm_output = generate(IR.example_crm())
    print(json.dumps(crm_output, indent=2))

    print("\n=========================================")
    print("TESTING ui_generator WITH RECIPES DOMAIN")
    print("=========================================")
    recipes_output = generate(IR.example_recipes())
    print(json.dumps(recipes_output, indent=2))
