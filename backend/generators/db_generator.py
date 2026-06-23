"""Database Generator module.

Generates complete MySQL 8 DDL schemas based on the Intermediate Representation,
sorting tables topologically to avoid foreign key dependency creation conflicts.
"""

from backend.core.ir import IR


def topological_sort(entities: list) -> list:
    """Sorts entities topologically based on foreign key constraints."""
    dependencies = {}
    entity_names = {e.name for e in entities}
    entity_map = {e.name: e for e in entities}
    
    for e in entities:
        dependencies[e.name] = set()
        for f in e.fields:
            for c in f.constraints:
                if c.startswith("FK->"):
                    # Format: FK->EntityName.FieldName
                    target_entity = c.split("->")[1].split(".")[0]
                    if target_entity in entity_names and target_entity != e.name:
                        dependencies[e.name].add(target_entity)
                        
    visited = {}
    order = []
    
    def visit(node):
        if visited.get(node) == "visiting":
            raise ValueError(f"Cycle detected in database relationships: {node}")
        if visited.get(node) == "visited":
            return
        visited[node] = "visiting"
        for parent in dependencies[node]:
            visit(parent)
        visited[node] = "visited"
        order.append(node)
        
    for name in entity_map:
        if name not in visited:
            visit(name)
            
    return [entity_map[name] for name in order]


# MySQL reserved words that require backtick quoting
MYSQL_RESERVED = {
    "order", "group", "table", "key", "index", "read", "write", "select",
    "insert", "update", "delete", "from", "where", "join", "column",
    "database", "schema", "primary", "foreign", "check", "unique",
    "constraint", "references", "default", "null", "not", "and", "or",
    "as", "on", "in", "is", "by", "set", "use", "show", "describe",
    "create", "drop", "alter", "add", "modify", "change", "rename",
    "truncate", "trigger", "view", "procedure", "function", "event",
    "user", "role", "grant", "revoke", "commit", "rollback", "status",
    "value", "values", "row", "rows", "match", "like", "between",
    "exists", "case", "when", "then", "else", "end", "limit", "offset",
    "interval", "year", "month", "day", "hour", "minute", "second",
    "current_date", "current_time", "current_timestamp",
}


def q(name: str) -> str:
    """Wraps an identifier in backticks if it's a MySQL reserved word or contains spaces."""
    if name.lower() in MYSQL_RESERVED or " " in name:
        return f"`{name}`"
    return name


def generate(ir: IR) -> dict:
    """Generates lists of tables and MySQL 8 DDL from the IR."""
    sorted_entities = topological_sort(ir.entities)
    table_names = [e.name for e in sorted_entities]

    statements = []
    for entity in sorted_entities:
        col_defs = []
        fk_clauses = []
        pk_fields = []
        for field in entity.fields:
            for c in field.constraints:
                if c.upper() == "PK":
                    pk_fields.append(field)
                    break

        for field in entity.fields:
            db_type = "VARCHAR(255)"
            t = field.type.lower()
            if t == "string":
                db_type = "VARCHAR(255)"
            elif t == "integer":
                db_type = "INT"
            elif t == "float":
                db_type = "DOUBLE"
            elif t == "boolean":
                db_type = "BOOLEAN"
            elif t == "datetime":
                db_type = "DATETIME"
            elif t == "date":
                db_type = "DATE"
            elif t == "text":
                db_type = "TEXT"
            elif t == "json":
                db_type = "JSON"
            elif t == "binary":
                db_type = "BLOB"

            col_constraints = []
            is_pk = field in pk_fields
            for c in field.constraints:
                c_upper = c.upper()
                if c_upper == "PK":
                    pass
                elif c_upper == "NOT NULL":
                    col_constraints.append("NOT NULL")
                elif c_upper == "UNIQUE":
                    col_constraints.append("UNIQUE")
                elif c.startswith("FK->"):
                    target = c.split("->")[1]
                    target_table, target_field = target.split(".")
                    fk_clauses.append(
                        f"    FOREIGN KEY ({q(field.name)}) "
                        f"REFERENCES {q(target_table)}({q(target_field)})"
                    )

            col_spec = f"    {q(field.name)} {db_type}"
            if is_pk:
                if len(pk_fields) == 1:
                    if t == "integer":
                        col_spec += " PRIMARY KEY AUTO_INCREMENT"
                    else:
                        col_spec += " PRIMARY KEY"
            if col_constraints:
                col_spec += " " + " ".join(col_constraints)
            col_defs.append(col_spec)

        if len(pk_fields) > 1:
            pk_names = ", ".join(q(f.name) for f in pk_fields)
            col_defs.append(f"    PRIMARY KEY ({pk_names})")

        for fk in fk_clauses:
            col_defs.append(fk)

        cols_str = ",\n".join(col_defs)
        create_stmt = f"CREATE TABLE {q(entity.name)} (\n{cols_str}\n);"
        statements.append(create_stmt)

    sql = "\n\n".join(statements)
    return {
        "tables": table_names,
        "sql": sql,
        "origin": "db_generator"
    }


if __name__ == "__main__":
    import json

    print("=========================================")
    print("TESTING db_generator WITH CRM DOMAIN")
    print("=========================================")
    crm_output = generate(IR.example_crm())
    print(json.dumps(crm_output, indent=2))

    print("\n=========================================")
    print("TESTING db_generator WITH RECIPES DOMAIN")
    print("=========================================")
    recipes_output = generate(IR.example_recipes())
    print(json.dumps(recipes_output, indent=2))
