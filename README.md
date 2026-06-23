# ⚡ AI Compiler Dashboard

**Live Demo**: [https://aicompiler-production-1a05.up.railway.app/](https://aicompiler-production-1a05.up.railway.app/)

An intelligent, end-to-end compiler pipeline that translates natural-language application descriptions into complete, validated, and simulated software configurations (MySQL DDL, REST API endpoints, UI layouts, RBAC matrices, and Security Rules). Features a self-healing validator/repair loop and a premium SaaS-style dashboard.

---

## 📐 System Design & Architecture

The AI Compiler operates as a multi-stage compiler. It parses human-intent prompts, models them into a canonical Intermediate Representation (IR), generates implementation configs, runs automated integrity validations, applies self-healing repairs, executes database logic inside a simulated sandboxed database, and links generated components back to source requirements via traceability mappings. It also supports iterative, parent-linked recompilation.

### Compilation Pipeline Flow

```mermaid
graph TD
    A[User Prompt / Recompile Prompt] --> B[FastAPI Backend]
    B -->|/compile| C[LLM Intent Extractor]
    B -->|/recompile parent_compile_id| C
    C -->|Atomic Reqs & Domain| D[LLM Assumption Engine]
    D -->|Implicit Roles, Auth, DB defaults| E[IR Builder]
    E -->|Canonical IR Model| F[Generators]
    
    subgraph Generators Stage
        F --> F1[MySQL DDL Generator]
        F --> F2[API Routes Generator]
        F --> F3[UI Page Layout Generator]
        F --> F4[RBAC Matrix Generator]
        F --> F5[Security Rule Generator]
    end
    
    F1 & F2 & F3 & F4 & F5 --> G[Validator]
    G -->|Detect Mismatches| H{Errors Found?}
    H -->|Yes| I[Self-Healing Repair Engine]
    I -->|Repaired Config| G
    H -->|No| J[MySQL Simulator Executor]
    
    subgraph Simulation sandboxing
        J --> J1[Create sim_ uuid Temp Schema]
        J1 --> J2[Execute Generated DDL]
        J2 --> J3[Topologically Seed Mock Rows]
        J3 --> J4[Verify Role Permission Conditions]
        J4 --> J5[Drop Temp Schema]
    end
    
    J5 --> K[Traceability & Coverage Mapper]
    K --> L[Reports & Metrics Engine]
    L --> M[SaaS Dashboard UI]
    
    M -->|Edit & Recompile parent_compile_id| B
```

### Component Breakdown
1. **LLM Orchestration (`backend/llm`)**:
   * **Intent Extractor**: Extracts domains and atomic requirements from natural language.
   * **Assumption Engine**: Infers authorization limits, roles, and schema defaults conditional on the domain to prevent biased layouts.
   * **JSON Client**: Enforces schema constraints on Gemini calls, runs a strict single-retry recovery loop for parsing errors, and tracks token usage.
2. **Intermediate Representation (`backend/core`)**:
   * Built on **Pydantic v2** models, representing `Fields` (with database types and constraints), `Entities`, `Relationships` (1-1, 1-N, N-N), `Pages`, `Roles`, and `Rules`.
   * Enforces referential integrity validators during parsing.
3. **Dynamic Generators (`backend/generators`)**:
   * **Database (MySQL 8)**: Sorts tables topologically by FK dependencies and emits backtick-quoted DDL.
   * **API**: Emits CRUD routes with security role guards.
   * **UI**: Emits layout metadata.
   * **RBAC & Rules**: Maps matrix controls and enforcement condition rules.
4. **Validation & Repair Engine (`backend/repair` & `backend/validators`)**:
   * Runs integrity checks (e.g. confirming UI pages bind to defined routes, routes exist on tables, permissions map to roles).
   * **Self-Healing Loop**: If a validation check fails, the repair engine dynamically updates the configurations to restore structural integrity.
5. **MySQL Simulator (`backend/simulator`)**:
   * Provisions a temporary database schema (`sim_*`), executes generated DDL, topologically seeds sample rows, evaluates join-based security rules under matching and mismatched user contexts, and cleans up the sandboxed schema.
6. **Reports & Metrics (`backend/reports`)**:
   * Compares traceability maps and generates requirements coverage audits, compilation reports, and performance/cost metric outputs.

---

## 🔄 User Flow

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant UI as Dashboard UI
    participant API as FastAPI Backend
    participant DB as MySQL DB
    participant Gemini as Google Gemini API

    User->>UI: Input Prompt (e.g., "Build a CRM") & Click Compile
    UI->>API: POST /compile { prompt }
    API->>Gemini: Parse prompt, extract domain & assumptions
    Gemini-->>API: Intent & Assumptions JSON
    API->>API: Build canonical IR & run generators (SQL, UI, API, RBAC, Rules)
    API->>API: Validate configs & run Self-Healing Repair loop (if needed)
    API->>DB: create temp schema, execute SQL, seed, test security rules, drop schema
    API->>DB: Save permanent compile log & metrics to compiles & evaluation_results tables
    API-->>UI: Return compiled config package + metadata
    UI->>UI: Render Hero Summary Card, metrics charts & activate default tab (Generated App)
    User->>UI: Inspect SQL DDL, API Routes, RBAC, Simulator logs, Coverage stats
    User->>UI: Click "Edit & Recompile" on compile state
    UI->>API: POST /recompile { parent_compile_id, edited_prompt }
    Note over API,DB: Re-runs pipeline, links runs in database parent-child hierarchy
    API-->>UI: Return updated compile package
```

1. **Prompt Entry**: The user inputs a description (e.g., a CRM, an inventory system) and submits.
2. **Instant Status Feedback**: Upon response, the **Hero Summary Card** displays status (`Success`/`Failed`), Compile ID, table/route counts, and coverage %.
3. **Exploration tabs**:
   * **Generated App**: Default tab on success. Allows inspecting clean DDL, API tables, UI Page JSON, and RBAC layouts.
   * **Overview**: Details atomic requirements, assumptions, and conflicts.
   * **Quality**: Displays validator reports, automatic repairs applied, and execution logs from the simulator sandbox.
   * **Traceability**: Offers interactive clicking on generated database tables/routes to trace them back to their origin requirements with confidence metrics.
   * **Technical**: Advanced debug metrics, costs, and full IR JSON.
4. **Iterative Refinement**: Clicking **Edit & Recompile** copies the configuration ID into a parent badge, letting users update the prompt and run recompiles linked directly in a parent-child hierarchy.

---

## 💾 Telemetry Database Schema

The backend logs all runs and evaluation results in a relational schema inside your primary database:

*   **`compiles`**: Stores execution status, domain metadata, parent-child links, and creation timestamps.
*   **`validation_reports`**: Captures granular checker logs (e.g. failed rules, severity, targets).
*   **`evaluation_results`**: Records pipeline latencies, retry counts, coverage percentages, and success scores.

---

## 🚀 Deployment Guide

### Prerequisites
*   Python 3.11+
*   MySQL Server (v8.0+)
*   Google Gemini API Key

---

### Local Setup & Installation

1. **Clone the repository**:
   ```bash
   git clone <your-repo-url>
   cd AI_Compiler
   ```

2. **Create a virtual environment**:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate  # On Windows
   source .venv/bin/activate  # On macOS/Linux
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**:
   Create a `.env` file in the root directory:
   ```env
   MYSQL_URL="mysql://username:password@localhost:3306/ai_compiler"
   GEMINI_API_KEY="your_google_gemini_api_key_here"
   ```

5. **Start the FastAPI Server**:
   ```bash
   python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
   ```
   Open your browser to `http://127.0.0.1:8000/` to access the dashboard.

---

### Deploying using Docker Compose
You can run both the database and application together in a containerized environment:

1. Configure your `.env` file in the root directory (ensure you provide a valid `GEMINI_API_KEY`).
2. Build and launch:
   ```bash
   docker compose up -d
   ```

---

### Deploying to Railway

1. **Push to GitHub**:
   Initialize git and push your repository:
   ```bash
   git init
   git add .
   git commit -m "Initial commit - AI Compiler Dashboard"
   git remote add origin <your-github-repo-url>
   git branch -M main
   git push -u origin main
   ```

2. **Create Railway Project**:
   * Go to [Railway](https://railway.app) and log in.
   * Click **New Project** -> **Deploy from GitHub repo** and select your repository.

3. **Provision Database**:
   * Within the same Railway project, click **New** -> **Database** -> **Add MySQL**.

4. **Link Environment Variables**:
   * Navigate to your web application service settings in Railway.
   * Go to **Variables** and add:
     * `GEMINI_API_KEY`: `your_gemini_api_key`
     * `MYSQL_URL`: `${{MySQL.MYSQL_URL}}` (Railway automatically references the connected database's connection string using this variable template).
   * Railway will automatically detect the `Dockerfile`, compile your python dependencies, connect to the database, and deploy the application.
