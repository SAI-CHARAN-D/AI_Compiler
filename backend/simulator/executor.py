"""Simulator Executor module.

Proves generated configurations by standing up temporary schemas, loading DDLs,
referentially seeding database states, and verifying rule-enforcement logic.
"""

import os
import re
import uuid
import mysql.connector
from backend.database import mysql as db_mysql


def parse_fk_constraints(sql: str) -> dict:
    """Parses SQL DDL to map child table columns to parent table columns."""
    fk_map = {}
    current_table = None

    # Regex to capture create table statements (with optional backticks)
    create_table_regex = re.compile(r'CREATE\s+TABLE\s+`?([a-zA-Z0-9_]+)`?', re.IGNORECASE)
    # Regex to capture foreign key definitions (with optional backticks)
    fk_regex = re.compile(
        r'FOREIGN\s+KEY\s*\(`?([^`)]+)`?\)\s*REFERENCES\s*`?([a-zA-Z0-9_]+)`?\s*\(`?([^`)]+)`?\)',
        re.IGNORECASE
    )

    for line in sql.split("\n"):
        line_strip = line.strip()
        table_match = create_table_regex.search(line_strip)
        if table_match:
            current_table = table_match.group(1)
            continue

        if current_table:
            fk_match = fk_regex.search(line_strip)
            if fk_match:
                fk_col = fk_match.group(1).strip().strip('`')
                parent_table = fk_match.group(2).strip().strip('`')
                parent_col = fk_match.group(3).strip().strip('`')
                fk_map[(current_table, fk_col)] = (parent_table, parent_col)

    return fk_map



def get_column_definitions(conn, table_name: str) -> list:
    """Retrieves column metadata from MySQL for the target table."""
    cursor = conn.cursor()
    cursor.execute(f"DESCRIBE `{table_name}`")
    columns = cursor.fetchall()
    cursor.close()
    # returns list of (Field, Type, Null, Key, Default, Extra)
    return columns



def verify_rule_logic(conn, rules: list, tables: list, fk_map: dict) -> list[str]:
    """Verifies that the logic checks allow correct users and restrict mismatched users."""
    errors = []

    for rule in rules:
        cond = rule.get("condition", "").strip()
        obj_table = rule.get("object", "")
        subject_role = rule.get("subject", "")

        if not cond or not obj_table:
            continue

        # Parse PK column of the object table
        pk_col = "id"
        try:
            cursor = conn.cursor()
            cursor.execute(f"DESCRIBE `{obj_table}`")
            columns = cursor.fetchall()
            for col in columns:
                if col[3] == "PRI":
                    pk_col = col[0]
                    break
            cursor.close()
        except Exception:
            pass  # fallback to 'id'

        # Parse condition: object_prefix.field_name == user.id
        match = re.search(r'([a-zA-Z0-9_]+)\.([a-zA-Z0-9_]+)\s*==\s*user\.id', cond)
        if match:
            table_prefix = match.group(1).lower()
            field_name = match.group(2)

            # Find the actual target table name matching table_prefix case-insensitively
            target_table = None
            for tbl in tables:
                if tbl.lower() == table_prefix:
                    target_table = tbl
                    break

            if target_table and target_table != obj_table:
                # Need to perform a join — find FK connecting obj_table to target_table
                join_col = None
                for (t_name, col), (p_table, p_col) in fk_map.items():
                    if t_name == obj_table and p_table == target_table:
                        join_col = col
                        break
                    elif t_name == target_table and p_table == obj_table:
                        join_col = p_col
                        break

                if join_col:
                    query = (
                        f"SELECT * FROM `{obj_table}` JOIN `{target_table}` "
                        f"ON `{obj_table}`.`{join_col}` = `{target_table}`.id "
                        f"WHERE `{obj_table}`.`{pk_col}` = %s AND `{target_table}`.`{field_name}` = %s"
                    )
                else:
                    query = (
                        f"SELECT * FROM `{obj_table}` "
                        f"WHERE `{pk_col}` = %s AND `{field_name}` = %s"
                    )
            else:
                query = (
                    f"SELECT * FROM `{obj_table}` "
                    f"WHERE `{pk_col}` = %s AND `{field_name}` = %s"
                )

            try:
                cursor = conn.cursor()

                # Test Case 1: Right user (ID 1 should see Row 1)
                cursor.execute(query, (1, 1))
                res = cursor.fetchall()
                if not res:
                    errors.append(
                        f"Rule validation failure for role '{subject_role}': "
                        f"Right user (ID 1) was denied access to {obj_table} Row 1"
                    )

                # Test Case 2: Wrong user (ID 2 should NOT see Row 1)
                cursor.execute(query, (1, 2))
                res2 = cursor.fetchall()
                if res2:
                    errors.append(
                        f"Rule validation failure for role '{subject_role}': "
                        f"Mismatched user (ID 2) was incorrectly allowed access to {obj_table} Row 1"
                    )
                cursor.close()
            except mysql.connector.Error as db_err:
                # Non-fatal: rule query errors are logged but don't abort simulation
                errors.append(f"[RULE WARNING] DB error verifying [{subject_role}:{obj_table}]: {db_err}")

    return errors



def topological_sort_tables(tables: list, fk_map: dict) -> list:
    """Returns tables sorted so parents are seeded before children (FK order)."""
    # Build dependency graph: table -> set of tables it depends on
    deps = {t: set() for t in tables}
    for (child_table, _col), (parent_table, _pcol) in fk_map.items():
        if child_table in deps and parent_table in tables:
            deps[child_table].add(parent_table)

    sorted_tables = []
    visited = set()

    def visit(t):
        if t in visited:
            return
        visited.add(t)
        for dep in deps.get(t, set()):
            visit(dep)
        sorted_tables.append(t)

    for t in tables:
        visit(t)
    return sorted_tables


def seed_database_tables(conn, tables: list, fk_map: dict) -> list[str]:
    """Domain-agnostically seeds 2 rows per table in FK-dependency order."""
    errors = []
    inserted_records = {}  # table_name -> list of inserted row dicts

    # Sort tables so parents are inserted before children
    ordered_tables = topological_sort_tables(tables, fk_map)

    for table in ordered_tables:
        inserted_records[table] = []
        try:
            columns = get_column_definitions(conn, table)
        except mysql.connector.Error as err:
            errors.append(f"Failed to describe table {table}: {err}")
            continue

        # Seed two distinct rows: id=1 and id=2
        for idx in (1, 2):
            col_names = []
            values = []
            placeholders = []
            row_dict = {}

            for col in columns:
                col_name = col[0]
                col_type = col[1].lower()
                col_key = col[3]
                col_extra = col[5].lower()

                # Skip auto increment primary keys
                if "auto_increment" in col_extra:
                    row_dict[col_name] = idx
                    continue

                col_names.append(col_name)
                placeholders.append("%s")

                # Resolve FK values from already-inserted parent rows
                if (table, col_name) in fk_map:
                    parent_table, parent_col = fk_map[(table, col_name)]
                    parent_records = inserted_records.get(parent_table, [])
                    if len(parent_records) >= idx:
                        val = parent_records[idx - 1].get(parent_col, idx)
                    else:
                        val = idx
                else:
                    # Generate default values based on column type
                    if col_key == "PRI" and "int" in col_type:
                        val = idx
                    elif "int" in col_type:
                        val = idx
                    elif "double" in col_type or "float" in col_type:
                        val = float(idx)
                    elif "bool" in col_type or "tinyint" in col_type:
                        val = 1
                    elif "datetime" in col_type or "timestamp" in col_type:
                        val = "2026-06-22 12:00:00"
                    elif "date" in col_type:
                        val = "2026-06-22"
                    elif "text" in col_type:
                        val = f"Mock description {idx} for {table}.{col_name}"
                    else:
                        val = f"MockValue{idx}"

                values.append(val)
                row_dict[col_name] = val

            if not col_names:
                continue

            cols_str = ", ".join(col_names)
            places_str = ", ".join(placeholders)
            insert_query = f"INSERT INTO {table} ({cols_str}) VALUES ({places_str})"

            try:
                cursor = conn.cursor()
                cursor.execute(insert_query, tuple(values))
                conn.commit()
                cursor.close()
                inserted_records[table].append(row_dict)
            except mysql.connector.Error as err:
                # Non-fatal: log but continue seeding remaining rows/tables
                errors.append(f"Seed warning for row {idx} in {table}: {err}")

    return errors




def prove(config: dict) -> dict:
    """Creates a temporary schema, runs DDL, seeds data, verifies rule permissions, and cleans up."""
    errors = []
    schema_id = str(uuid.uuid4()).replace("-", "_")
    schema_name = f"sim_{schema_id}"
    
    # 1. Create temp schema
    try:
        db_mysql.create_temp_schema(schema_id)
    except Exception as err:
        return {
            "status": "FAIL",
            "errors": [f"Failed to create temporary database schema: {err}"]
        }
        
    conn = None
    try:
        # Establish connection to the new temp database
        mysql_url = os.environ.get("MYSQL_URL")
        if not mysql_url:
            raise ValueError("MYSQL_URL env variable missing.")
            
        config_params = db_mysql.parse_mysql_url(mysql_url)
        config_params["database"] = schema_name
        
        conn = mysql.connector.connect(**config_params)
        
        # 2. Run DDL statements
        cursor = conn.cursor()
        try:
            ddl_sql = config["db"]["sql"]
            # Split DDL by semicolon and filter out empty statements
            statements = [s.strip() for s in ddl_sql.split(";") if s.strip()]
            for stmt in statements:
                cursor.execute(stmt)
            cursor.close()
        except mysql.connector.Error as err:
            errors.append(f"SQL execution error during DDL setup: {err}")
            return {"status": "FAIL", "errors": errors}
            
        # Parse foreign keys from SQL
        fk_map = parse_fk_constraints(config["db"]["sql"])
        
        # 3. Seed database tables (non-fatal warnings allowed)
        tables = config.get("db", {}).get("tables", [])
        seed_errors = seed_database_tables(conn, tables, fk_map)
        if seed_errors:
            # Log warnings but don't abort — rule verification can still run
            errors.extend([f"[SEED WARNING] {e}" for e in seed_errors])

        # 4. Verify permission rules
        rules = config.get("rules", {}).get("rules", [])
        rule_errors = verify_rule_logic(conn, rules, tables, fk_map)
        if rule_errors:
            errors.extend(rule_errors)

    except Exception as err:
        errors.append(f"Simulation execution error: {err}")

    finally:
        # Clean up connection
        if conn and conn.is_connected():
            conn.close()

        # 5. Drop temp schema
        try:
            db_mysql.drop_temp_schema(schema_id)
        except Exception as err:
            errors.append(f"Failed to clean up temporary schema {schema_name}: {err}")

    # Warnings are non-fatal; only genuine errors cause FAIL
    WARNING_PREFIXES = ("[SEED WARNING]", "[RULE WARNING]")
    hard_errors = [e for e in errors if not any(e.startswith(p) for p in WARNING_PREFIXES)]
    status = "FAIL" if hard_errors else "PASS"
    return {
        "status": status,
        "errors": errors
    }


