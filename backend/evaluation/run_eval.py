"""Run Eval module for executing the compiler over evaluation datasets and measuring metrics.

Executes the 16 test prompts, records metrics into the database, prints aggregates,
and performs a determinism test running one prompt three times.
"""

import os
import time
import json
import traceback
from typing import Dict, Any

from backend.database import mysql as db_mysql
from backend.evaluation.dataset import TEST_DATASET
from backend.app import run_compilation_pipeline
from backend.llm.client import get_and_reset_global_retries


def ensure_evaluation_columns():
    """Adds prompt, category, success, latency_ms, repairs, and coverage columns if missing."""
    conn = db_mysql.get_connection()
    cursor = conn.cursor()
    
    # Check if database exists, switch to it
    mysql_url = os.environ.get("MYSQL_URL", "")
    config = db_mysql.parse_mysql_url(mysql_url)
    db_name = config.get("database") or "ai_compiler"
    cursor.execute(f"USE {db_name}")
    
    columns_to_add = [
        ("prompt", "TEXT NULL"),
        ("category", "VARCHAR(100) NULL"),
        ("success", "TINYINT NOT NULL DEFAULT 0"),
        ("latency_ms", "INT NOT NULL DEFAULT 0"),
        ("repairs", "TEXT NULL"),
        ("coverage", "DOUBLE NULL"),
    ]
    for col_name, col_def in columns_to_add:
        try:
            cursor.execute(f"ALTER TABLE evaluation_results ADD COLUMN {col_name} {col_def}")
        except Exception:
            # Column already exists
            pass
            
    conn.commit()
    cursor.close()
    conn.close()


def insert_failed_compile(prompt: str, category: str, error_msg: str, elapsed_ms: int, retries: int) -> int:
    """Inserts a stub for a failed compilation that didn't complete the pipeline."""
    conn = db_mysql.get_connection()
    cursor = conn.cursor()
    
    # 1. Insert into compiles
    cursor.execute(
        "INSERT INTO compiles (domain, status) VALUES (%s, %s)",
        ("Failed Compilation", "failed")
    )
    compile_id = cursor.lastrowid
    
    # 2. Insert into evaluation_results
    cursor.execute(
        "INSERT INTO evaluation_results (compile_id, prompt, category, success, retries, failure_type, latency_ms, repairs, coverage, score) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (compile_id, prompt, category, 0, retries, error_msg, elapsed_ms, "[]", 0.0, 0.0)
    )
    
    conn.commit()
    cursor.close()
    conn.close()
    return compile_id


def update_evaluation_record(compile_id: int, prompt: str, category: str, success: int, latency_ms: int, repairs: str, coverage: float, failure_type: str):
    """Updates the evaluation_results row created during run_compilation_pipeline with extra evaluation info."""
    conn = db_mysql.get_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        UPDATE evaluation_results 
        SET prompt = %s, category = %s, success = %s, latency_ms = %s, repairs = %s, coverage = %s, failure_type = %s, score = %s
        WHERE compile_id = %s
    """, (prompt, category, success, latency_ms, repairs, coverage, failure_type, float(success), compile_id))
    
    conn.commit()
    cursor.close()
    conn.close()


def run_evaluation():
    print("Initializing Database and Schema...")
    db_mysql.initialize_database()
    ensure_evaluation_columns()

    print(f"\nStarting evaluation of {len(TEST_DATASET)} prompts across 4 categories...\n")

    # Telemetry tracking variables
    total_runs = 0
    success_count = 0
    total_retries = 0
    total_latency = 0
    failure_type_counts = {}

    for idx, item in enumerate(TEST_DATASET):
        prompt = item["prompt"]
        category = item["category"]

        print(f"[{idx+1}/{len(TEST_DATASET)}] [Category: {category}] Prompt: \"{prompt[:60]}...\"")
        
        # Reset retry counter and start timing
        get_and_reset_global_retries()
        start_time = time.time()
        
        success = 0
        retries = 0
        failure_type = None
        latency_ms = 0
        repairs_applied = "[]"
        coverage_pct = 0.0
        compile_id = -1

        try:
            # Execute pipeline and raise any internal errors (no silent fallback to doctor scheduler)
            result = run_compilation_pipeline(prompt, raise_on_error=True)
            elapsed = int((time.time() - start_time) * 1000)

            compile_id = result.get("compile_id", -1)
            validation_errors = result.get("validation", [])
            repairs = result.get("repairs", [])
            execution = result.get("execution", {})
            coverage_pct = result.get("coverage", {}).get("coverage_pct", 0.0)

            # A run is successful only if the simulator execution status is 'PASS'
            if execution.get("status") == "PASS":
                success = 1
                failure_type = None
            else:
                success = 0
                if validation_errors:
                    failure_type = "Validation Failure"
                else:
                    failure_type = "Simulation Failure"

            retries = get_and_reset_global_retries()
            latency_ms = result.get("metrics", {}).get("latency_ms", elapsed)
            repairs_applied = json.dumps(repairs)

            # Update DB with evaluation info
            update_evaluation_record(compile_id, prompt, category, success, latency_ms, repairs_applied, coverage_pct, failure_type)

        except Exception as e:
            elapsed = int((time.time() - start_time) * 1000)
            success = 0
            retries = get_and_reset_global_retries()
            latency_ms = elapsed
            failure_type = type(e).__name__
            repairs_applied = "[]"
            coverage_pct = 0.0
            
            # Log full stack trace for failures to console
            print(f"  [ERROR] Pipeline exception raised:")
            traceback.print_exc()

            # Insert failed stub
            compile_id = insert_failed_compile(prompt, category, failure_type, latency_ms, retries)

        # Update aggregates
        total_runs += 1
        success_count += success
        total_retries += retries
        total_latency += latency_ms
        if failure_type:
            failure_type_counts[failure_type] = failure_type_counts.get(failure_type, 0) + 1

        print(f"  -> Result: {'PASS' if success == 1 else 'FAIL'}")
        print(f"  -> Latency: {latency_ms} ms")
        print(f"  -> Retries: {retries}")
        print(f"  -> Failure Type: {failure_type}")
        print(f"  -> Coverage: {coverage_pct}%")
        print(f"  -> Compile ID: {compile_id}\n")

    # Display Aggregate Summary
    success_rate = (success_count / total_runs) * 100 if total_runs > 0 else 0
    avg_retries = total_retries / total_runs if total_runs > 0 else 0
    avg_latency = total_latency / total_runs if total_runs > 0 else 0

    print("=" * 60)
    print(" EVALUATION COMPLETED SUMMARY")
    print("=" * 60)
    print(f"Total Runs:          {total_runs}")
    print(f"Success Rate:        {success_rate:.2f}% ({success_count}/{total_runs} passed)")
    print(f"Average Latency:     {avg_latency:.2f} ms")
    print(f"Average Retries:     {avg_retries:.2f}")
    print("\nFailure Type Breakdown:")
    if failure_type_counts:
        for ftype, count in failure_type_counts.items():
            print(f"  - {ftype}: {count}")
    else:
        print("  - None (All runs passed!)")
    print("=" * 60)

    # Determinism Test
    print("\nRunning Determinism Test...")
    det_prompt = TEST_DATASET[0]["prompt"]
    print(f"Prompt: \"{det_prompt[:60]}...\"")
    
    ir_outputs = []
    det_success = True
    
    for i in range(3):
        print(f"  Run {i+1}/3...")
        try:
            res = run_compilation_pipeline(det_prompt, raise_on_error=True)
            # Serialize canonical representation
            ir_json = json.dumps(res.get("ir", {}), sort_keys=True)
            ir_outputs.append(ir_json)
        except Exception as e:
            print(f"  [ERROR] Determinism run {i+1} failed: {e}")
            det_success = False
            break

    if det_success and len(ir_outputs) == 3:
        # Assert equality of IR outputs
        try:
            assert ir_outputs[0] == ir_outputs[1], "Run 1 and Run 2 IRs are not identical!"
            assert ir_outputs[1] == ir_outputs[2], "Run 2 and Run 3 IRs are not identical!"
            print("\nDeterminism Test: PASS (All three IR outputs are identical)")
        except AssertionError as assert_err:
            print(f"\nDeterminism Test: FAIL ({assert_err})")
            det_success = False
    else:
        print("\nDeterminism Test: FAIL (One or more runs crashed)")
        
    return det_success


if __name__ == "__main__":
    run_evaluation()
