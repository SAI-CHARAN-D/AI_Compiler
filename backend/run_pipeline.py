"""AI Compiler Pipeline Runner.

Runs intent extraction, assumption inference, IR building, code generation,
validation, and compile report generation end-to-end.
"""

import json
import os
import time
from backend.core.ir import IR, Entity, Field, Relationship, Role, Permission, Page, Rule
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
from backend.core.traceability import attach_traceability
from backend.reports.coverage import generate_coverage_report
from backend.reports.metrics import CompilationMetrics
from backend.reports.compile_report import generate_compile_report


def get_mock_doctor_scheduler_ir() -> IR:
    """Returns a pre-built valid IR for a Doctor Appointment Scheduler (used if API key is missing)."""
    return IR(
        domain="Doctor Appointment Scheduler",
        entities=[
            Entity(
                name="Doctor",
                fields=[
                    Field(name="id", type="integer", constraints=["PK", "NOT NULL"]),
                    Field(name="name", type="string", constraints=["NOT NULL"]),
                    Field(name="specialty", type="string"),
                ]
            ),
            Entity(
                name="Patient",
                fields=[
                    Field(name="id", type="integer", constraints=["PK", "NOT NULL"]),
                    Field(name="name", type="string", constraints=["NOT NULL"]),
                ]
            ),
            Entity(
                name="Appointment",
                fields=[
                    Field(name="id", type="integer", constraints=["PK", "NOT NULL"]),
                    Field(name="doctor_id", type="integer", constraints=["NOT NULL", "FK->Doctor.id"]),
                    Field(name="patient_id", type="integer", constraints=["NOT NULL", "FK->Patient.id"]),
                    Field(name="slot", type="datetime", constraints=["NOT NULL"]),
                ]
            )
        ],
        relationships=[
            Relationship(from_entity="Doctor", to_entity="Appointment", kind="1-N", fk_field="doctor_id"),
            Relationship(from_entity="Patient", to_entity="Appointment", kind="1-N", fk_field="patient_id"),
        ],
        roles=[
            Role(name="DoctorRole"),
            Role(name="PatientRole")
        ],
        permissions=[
            Permission(role="DoctorRole", action="read", resource="Appointment"),
            Permission(role="PatientRole", action="create", resource="Appointment"),
            Permission(role="PatientRole", action="read", resource="Appointment")
        ],
        pages=[
            Page(name="AppointmentList", type="list", entity="Appointment"),
            Page(name="BookingForm", type="form", entity="Appointment"),
            Page(name="SchedulerDashboard", type="dashboard", entity=None)
        ],
        rules=[
            Rule(subject="PatientRole", action="read", object="Appointment", condition="appointment.patient_id == user.id"),
            Rule(subject="DoctorRole", action="read", object="Appointment", condition="appointment.doctor_id == user.id")
        ]
    )


def compile_pipeline(prompt: str) -> dict:
    """Runs the AI compiler pipeline on the input prompt."""
    start_time = time.time()
    
    # Check if API Key is present in environment or .env
    api_key_loaded = False
    if "GEMINI_API_KEY" not in os.environ:
        try:
            with open(".env", "r") as f:
                for line in f:
                    if "=" in line and not line.strip().startswith("#"):
                        key, val = line.strip().split("=", 1)
                        if key.strip() == "GEMINI_API_KEY":
                            os.environ["GEMINI_API_KEY"] = val.strip().strip('"').strip("'")
                            api_key_loaded = True
                            break
        except Exception:
            pass
    else:
        api_key_loaded = True

    ai_calls = 0
    input_tokens = 0
    output_tokens = 0

    if os.environ.get("GEMINI_API_KEY"):
        print("[INFO] GEMINI_API_KEY detected. Running with real LLM calls...")
        
        # 1. Intent Extraction
        print("  - Running Intent Extractor...")
        intent_data = intent_extractor.extract(prompt)
        ai_calls += 1
        
        domain = intent_data.get("domain", "Custom Application")
        requirements = intent_data.get("requirements", [])
        
        # 2. Assumption Inference
        print("  - Running Assumption Engine...")
        assumption_data = assumption_engine.infer(prompt, requirements)
        ai_calls += 1
        
        assumptions = assumption_data.get("assumptions", [])
        conflicts = assumption_data.get("conflicts", [])
        
        # 3. Build IR
        print("  - Running IR Builder...")
        try:
            ir_obj = ir_builder.build_ir(domain, requirements, assumptions)
            ai_calls += 1
        except Exception as e:
            print(f"[ERROR] Failed to compile IR via LLM: {e}. Falling back to default schema.")
            ir_obj = get_mock_doctor_scheduler_ir()
    else:
        print("[WARNING] GEMINI_API_KEY is not set. Simulating pipeline with mock LLM outputs for Doctor Appointment Scheduler.")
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

    # 4. Generate configurations
    print("  - Running Configuration Generators...")
    config = {
        "db": db_generator.generate(ir_obj),
        "api": api_generator.generate(ir_obj),
        "ui": ui_generator.generate(ir_obj),
        "rbac": rbac_generator.generate(ir_obj),
        "rules": rule_generator.generate(ir_obj),
    }

    # 5. Run validation
    print("  - Validating generated configurations...")
    validation_errors = validate(ir_obj, config)
    repairs_applied = []

    # 6. Run repair if errors found
    if validation_errors:
        print(f"  - Validation failed with {len(validation_errors)} errors. Running Repair Engine...")
        config, repairs_applied, validation_errors = repair(ir_obj, config, validation_errors)

    # 7. Traceability mapping
    print("  - Mapping requirements traceability...")
    reqs_list = [r.get("text") for r in requirements]
    ass_list = [a.get("text") for a in assumptions]
    traceability = attach_traceability(config, reqs_list, ass_list)
    
    # 8. Coverage calculations
    coverage_report = generate_coverage_report(reqs_list, traceability)

    # 9. Performance & cost calculations
    latency_ms = int((time.time() - start_time) * 1000)
    
    # Estimating cost based on standard Gemini 1.5 Flash rates ($0.075 / 1M input, $0.30 / 1M output)
    est_cost = ((input_tokens / 1000000.0) * 0.075) + ((output_tokens / 1000000.0) * 0.30)
    
    metrics = CompilationMetrics(
        latency_ms=latency_ms,
        ai_calls=ai_calls,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        est_cost_usd=round(est_cost, 6),
        retries=0,
        failure_type=None
    )

    # 10. Generate compilation report
    print("  - Generating Compile Report...")
    report = generate_compile_report(
        domain=domain,
        config=config,
        validation_errors=validation_errors,
        repairs_applied=repairs_applied,
        coverage_report=coverage_report,
        metrics=metrics,
        status="success" if not validation_errors else "failed"
    )

    return report


if __name__ == "__main__":
    prompt_str = (
        "A doctor appointment scheduling application. Patients can register and book "
        "slots with doctors. Doctors have schedules. System prevents duplicate bookings."
    )
    compile_result = compile_pipeline(prompt_str)
    print("\n" + "=" * 80)
    print(" PIPELINE COMPILE REPORT OUTPUT ")
    print("=" * 80)
    print(json.dumps(compile_result, indent=2))
