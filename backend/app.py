"""AI Compiler Backend Application.

Provides a FastAPI server with `/compile` and `/recompile` endpoints to compile
natural-language app descriptions into validated and simulated configs.
"""

import os
import time
from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# Import pipeline submodules
from backend.core.ir import IR
from backend.llm import intent_extractor, assumption_engine
from backend.core import ir_builder
from backend.generators import (
    db_generator,
    api_generator,
    ui_generator,
    rbac_generator,
    rule_generator,
)
from backend.validators.validator import validate
from backend.repair.repair_engine import repair
from backend.simulator import executor
from backend.core.traceability import attach_traceability
from backend.reports.coverage import generate_coverage_report
from backend.reports.metrics import CompilationMetrics
from backend.reports.compile_report import generate_compile_report
from backend.database import mysql as db_mysql

from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="AI Compiler API",
    description="Compiles natural-language app descriptions into validated app configs.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    try:
        db_mysql.initialize_database()
        print("Database initialized successfully!")
    except Exception as e:
        print(f"Database initialization warning: {e}")



class CompileRequest(BaseModel):
    prompt: str


class RecompileRequest(BaseModel):
    parent_compile_id: int
    edited_prompt: str


class CompileResponse(BaseModel):
    compile_id: int
    status: str
    requirements: list
    assumptions: list
    conflicts: list
    ir: dict
    config: dict
    traceability: list
    validation: list
    repairs: list
    coverage: dict
    execution: dict
    compile_report: dict
    metrics: dict


# Pre-populated doctor scheduler IR as fallback
from backend.run_pipeline import get_mock_doctor_scheduler_ir


def run_compilation_pipeline(prompt: str, parent_compile_id: Optional[int] = None, raise_on_error: bool = False) -> dict:
    start_time = time.time()
    
    # Check if API Key is present in environment or .env
    if "GEMINI_API_KEY" not in os.environ:
        try:
            with open(".env", "r") as f:
                for line in f:
                    if "=" in line and not line.strip().startswith("#"):
                        key, val = line.strip().split("=", 1)
                        if key.strip() == "GEMINI_API_KEY":
                            os.environ["GEMINI_API_KEY"] = val.strip().strip('"').strip("'")
                            break
        except Exception:
            pass

    ai_calls = 0
    input_tokens = 0
    output_tokens = 0

    if os.environ.get("GEMINI_API_KEY"):
        # Real AI Pipeline
        try:
            intent_data = intent_extractor.extract(prompt)
            ai_calls += 1
            domain = intent_data.get("domain", "Custom Application")
            requirements = intent_data.get("requirements", [])

            assumption_data = assumption_engine.infer(prompt, requirements)
            ai_calls += 1
            assumptions = assumption_data.get("assumptions", [])
            conflicts = assumption_data.get("conflicts", [])

            ir_obj = ir_builder.build_ir(domain, requirements, assumptions)
            ai_calls += 1
        except Exception as e:
            if raise_on_error:
                raise e
            print(f"[ERROR] Real AI Pipeline failed: {e}")
            import traceback
            traceback.print_exc()
            # Fallback
            domain = "Doctor Appointment Scheduler"
            requirements = [
                {"id": "REQ-001", "text": "Patients can book appointments with doctors."},
                {"id": "REQ-002", "text": "Doctors can set their availability schedules."}
            ]
            assumptions = [{"id": "ASM-001", "text": "Default appointment length is 30m.", "confidence": 0.9, "reasoning": "Fallback"}]
            conflicts = []
            ir_obj = get_mock_doctor_scheduler_ir()
    else:
        # Simulation/Mock Pipeline
        domain = "Doctor Appointment Scheduler"
        requirements = [
            {"id": "REQ-001", "text": "Patients can book appointments with doctors."},
            {"id": "REQ-002", "text": "Doctors can set their availability schedules."},
            {"id": "REQ-003", "text": "System must prevent double bookings."}
        ]
        assumptions = [
            {"id": "ASM-001", "text": "Roles are PatientRole and DoctorRole.", "confidence": 0.95, "reasoning": "Extracted from context"},
            {"id": "ASM-002", "text": "Database primary keys are integers.", "confidence": 0.90, "reasoning": "Standard mapping"}
        ]
        conflicts = []
        ir_obj = get_mock_doctor_scheduler_ir()

    # 4. Generate configs
    config = {
        "db": db_generator.generate(ir_obj),
        "api": api_generator.generate(ir_obj),
        "ui": ui_generator.generate(ir_obj),
        "rbac": rbac_generator.generate(ir_obj),
        "rules": rule_generator.generate(ir_obj),
    }

    # 5. Validate & Repair
    validation_errors = validate(ir_obj, config)
    repairs_applied = []
    if validation_errors:
        config, repairs_applied, validation_errors = repair(ir_obj, config, validation_errors)

    # 6. Prove / Simulate
    execution_result = executor.prove(config)

    # 7. Traceability & Coverage
    reqs_text = [r.get("text") for r in requirements]
    ass_text = [a.get("text") for a in assumptions]
    traceability = attach_traceability(config, reqs_text, ass_text)
    coverage = generate_coverage_report(reqs_text, traceability)

    # 8. Time latency & calculate metrics
    latency_ms = int((time.time() - start_time) * 1000)
    est_cost = ((input_tokens / 1000000.0) * 0.075) + ((output_tokens / 1000000.0) * 0.30)
    
    metrics_obj = CompilationMetrics(
        latency_ms=latency_ms,
        ai_calls=ai_calls,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        est_cost_usd=round(est_cost, 6),
        retries=0,
        failure_type=None
    )
    
    # 9. Build reports
    status = "success" if execution_result["status"] == "PASS" and not validation_errors else "failed"
    compile_report = generate_compile_report(
        domain=domain,
        config=config,
        validation_errors=validation_errors,
        repairs_applied=repairs_applied,
        coverage_report=coverage,
        metrics=metrics_obj,
        status=status
    )

    # 10. Save to MySQL
    try:
        compile_id = db_mysql.save_compile(
            domain=domain,
            status=status,
            parent_compile_id=parent_compile_id,
            validation_errors=validation_errors,
            metrics=metrics_obj.model_dump()
        )
    except Exception as db_err:
        print(f"[ERROR] Failed to save compile to database: {db_err}")
        compile_id = -1

    return {
        "compile_id": compile_id,
        "status": status,
        "requirements": requirements,
        "assumptions": assumptions,
        "conflicts": conflicts,
        "ir": ir_obj.model_dump() if hasattr(ir_obj, "model_dump") else ir_obj,
        "config": config,
        "traceability": traceability,
        "validation": validation_errors,
        "repairs": repairs_applied,
        "coverage": coverage,
        "execution": execution_result,
        "compile_report": compile_report,
        "metrics": metrics_obj.model_dump()
    }


@app.post("/compile", response_model=CompileResponse)
async def compile_app(request: CompileRequest):
    """Compiles a new app from the natural-language prompt."""
    result = run_compilation_pipeline(request.prompt)
    if result["compile_id"] == -1:
        mysql_url = os.environ.get("MYSQL_URL")
        if not mysql_url:
            raise HTTPException(
                status_code=500, 
                detail="Database connection failed: MYSQL_URL environment variable is missing on Railway."
            )
        else:
            raise HTTPException(
                status_code=500, 
                detail="Database connection failed: Unable to connect to the MySQL database. Please verify your host/credentials."
            )
    return result


from fastapi.staticfiles import StaticFiles

@app.post("/recompile", response_model=CompileResponse)
async def recompile_app(request: RecompileRequest):
    """Recompiles an app, linking back to a parent compilation ID."""
    result = run_compilation_pipeline(request.edited_prompt, parent_compile_id=request.parent_compile_id)
    if result["compile_id"] == -1:
        mysql_url = os.environ.get("MYSQL_URL")
        if not mysql_url:
            raise HTTPException(
                status_code=500, 
                detail="Database connection failed: MYSQL_URL environment variable is missing on Railway."
            )
        else:
            raise HTTPException(
                status_code=500, 
                detail="Database connection failed: Unable to connect to the MySQL database. Please verify your host/credentials."
            )
    return result


app.mount("/", StaticFiles(directory="frontend", html=True), name="static")


if __name__ == "__main__":
    import uvicorn
    try:
        db_mysql.initialize_database()
        print("Database initialized successfully!")
    except Exception as e:
        print(f"Database initialization warning: {e}")
        
    uvicorn.run("backend.app:app", host="127.0.0.1", port=8000, reload=False)
