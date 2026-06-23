"""MySQL database connector module.

Manages connection pooling, parsing of MYSQL_URL, schema creation/dropping,
and initialization of core compiler telemetry tables.
"""

import os
import re
from urllib.parse import urlparse
import mysql.connector
from mysql.connector import pooling

_connection_pool = None


def parse_mysql_url(url: str) -> dict:
    """Parses a MySQL connection URL into parameters compatible with mysql-connector."""
    parsed = urlparse(url)
    # Default parameters
    config = {
        "host": parsed.hostname or "127.0.0.1",
        "port": parsed.port or 3306,
        "user": parsed.username or "root",
        "password": parsed.password or "",
        "database": parsed.path.lstrip("/") or None
    }
    return config


def get_connection(include_db: bool = True) -> mysql.connector.MySQLConnection:
    """Creates a connection using connection details loaded from environment/env file."""
    # Load .env manually if not loaded
    if "MYSQL_URL" not in os.environ:
        try:
            with open(".env", "r") as f:
                for line in f:
                    if "=" in line and not line.strip().startswith("#"):
                        key, val = line.strip().split("=", 1)
                        if key.strip() == "MYSQL_URL":
                            os.environ["MYSQL_URL"] = val.strip().strip('"').strip("'")
                            break
        except Exception:
            pass

    mysql_url = os.environ.get("MYSQL_URL")
    if not mysql_url:
        raise ValueError("MYSQL_URL environment variable is missing.")

    config = parse_mysql_url(mysql_url)
    
    if not include_db:
        config["database"] = None

    # Connect directly
    conn = mysql.connector.connect(**config)
    return conn


def initialize_database():
    """Initializes the database schema and creates core compile tracking tables."""
    conn = get_connection(include_db=False)
    cursor = conn.cursor()
    
    # Extract target database name
    mysql_url = os.environ.get("MYSQL_URL", "")
    config = parse_mysql_url(mysql_url)
    db_name = config.get("database")
    
    if not db_name:
        db_name = "ai_compiler"
        
    cursor.execute(f"CREATE DATABASE IF NOT EXISTS {db_name}")
    cursor.execute(f"USE {db_name}")

    # 1. compiles table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS compiles (
            id INT AUTO_INCREMENT PRIMARY KEY,
            parent_compile_id INT NULL,
            domain VARCHAR(255) NOT NULL,
            status VARCHAR(50) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (parent_compile_id) REFERENCES compiles(id) ON DELETE SET NULL
        )
    """)

    # 2. validation_reports table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS validation_reports (
            id INT AUTO_INCREMENT PRIMARY KEY,
            compile_id INT NOT NULL,
            check_name VARCHAR(100) NOT NULL,
            severity VARCHAR(50) NOT NULL,
            detail TEXT NOT NULL,
            target VARCHAR(255) NOT NULL,
            FOREIGN KEY (compile_id) REFERENCES compiles(id) ON DELETE CASCADE
        )
    """)

    # 3. evaluation_results table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS evaluation_results (
            id INT AUTO_INCREMENT PRIMARY KEY,
            compile_id INT NOT NULL,
            retries INT NOT NULL DEFAULT 0,
            failure_type VARCHAR(255) NULL,
            score DOUBLE NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (compile_id) REFERENCES compiles(id) ON DELETE CASCADE
        )
    """)
    
    conn.commit()
    cursor.close()
    conn.close()


def create_temp_schema(schema_id: str):
    """Creates a temporary database schema for testing configs."""
    clean_id = re.sub(r'[^a-zA-Z0-9_]', '', schema_id)
    schema_name = f"sim_{clean_id}"
    
    conn = get_connection(include_db=False)
    cursor = conn.cursor()
    cursor.execute(f"CREATE DATABASE IF NOT EXISTS {schema_name}")
    cursor.close()
    conn.close()


def drop_temp_schema(schema_id: str):
    """Drops a temporary database schema."""
    clean_id = re.sub(r'[^a-zA-Z0-9_]', '', schema_id)
    schema_name = f"sim_{clean_id}"
    
    conn = get_connection(include_db=False)
    cursor = conn.cursor()
    cursor.execute(f"DROP DATABASE IF EXISTS {schema_name}")
    cursor.close()
    conn.close()
    
def save_compile(
    domain: str,
    status: str,
    parent_compile_id: any,
    validation_errors: list,
    metrics: dict
) -> int:
    """Saves compile details to MySQL and returns the compile_id."""
    conn = get_connection()
    cursor = conn.cursor()
    
    # 1. Insert into compiles
    cursor.execute(
        "INSERT INTO compiles (domain, status, parent_compile_id) VALUES (%s, %s, %s)",
        (domain, status, parent_compile_id)
    )
    compile_id = cursor.lastrowid
    
    # 2. Insert validation errors
    for err in validation_errors:
        cursor.execute(
            "INSERT INTO validation_reports (compile_id, check_name, severity, detail, target) "
            "VALUES (%s, %s, %s, %s, %s)",
            (compile_id, err.get("check"), err.get("severity"), err.get("detail"), err.get("target"))
        )
        
    # 3. Insert evaluation results
    retries = metrics.get("retries", 0)
    failure_type = metrics.get("failure_type")
    score = 1.0 if status == "success" else 0.0
    cursor.execute(
        "INSERT INTO evaluation_results (compile_id, retries, failure_type, score) VALUES (%s, %s, %s, %s)",
        (compile_id, retries, failure_type, score)
    )
    
    conn.commit()
    cursor.close()
    conn.close()
    return compile_id

