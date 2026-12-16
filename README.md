# RailSetu — Automatic Block Planning & Operational Optimization

> **Smart India Hackathon 2026 · Problem Statement SIH26027**  
> Ministry of Railways, Government of India — Team TrackForce  
> South Central Railway · Secunderabad Division · SC → BBN Corridor

---

## Table of Contents

1. [What is RailSetu?](#1-what-is-railsetu)
2. [The Problem it Solves](#2-the-problem-it-solves)
3. [Quick Setup & Running Locally](#3-quick-setup--running-locally)
4. [Demo Accounts & Test Data](#4-demo-accounts--test-data)
5. [System Architecture — Overview](#5-system-architecture--overview)
6. [The 9-Stage Pipeline — In Depth](#6-the-9-stage-pipeline--in-depth)
7. [Tech Stack](#7-tech-stack)
8. [Repository Layout](#8-repository-layout)
9. [API Reference](#9-api-reference)
10. [Key Design Decisions](#10-key-design-decisions)
11. [What Makes RailSetu Unique](#11-what-makes-railsetu-unique)

---

## 1. What is RailSetu?

**RailSetu** ("Rail Bridge" in Hindi) is a full-stack decision-support system for railway infrastructure maintenance scheduling. It automatically plans **Joint Integrated Maintenance Blocks** — coordinated track closures across multiple departments — by fusing real-time sensor telemetry, machine learning predictions, and constraint-based optimization into a single end-to-end pipeline.

**In plain terms:** instead of Civil, Signalling, and Electrical departments each requesting a separate track closure for work on the same stretch of track (tripling train delays and wasting machinery time), RailSetu automatically detects that overlap and schedules one coordinated closure for all three — verified by a human Section Controller before anything goes live.

---

## 2. The Problem it Solves

Indian Railways' maintenance departments currently operate in silos:

- The **Civil department** finds a track geometry defect and applies for a 4-hour block.
- The **Signalling department** finds a relay issue at the same location and applies for its own block.
- The **Electrical department** finds OHE wear at the same location and applies for a third block.

**Result:** three separate closures, three rounds of train delays, and expensive maintenance machinery sitting idle between them.

**RailSetu's solution:**
1. Ingests sensor data from all departments into a single pipeline.
2. Maps every record to a **common linear coordinate** (chainage km) so "same location" can be detected cross-department.
3. Runs **ML models** to predict failure risk and train delay impact.
4. Uses **constraint programming** to find the optimal joint closure window.
5. **Bundles** co-located tasks from different departments into one block.
6. Presents the schedule to a human **Section Controller** with full AI explainability (SHAP values) before approving.
7. **Monitors execution** in real time and re-optimizes automatically if disruptions occur.

---

## 3. Quick Setup & Running Locally

### Prerequisites

| Tool | Version |
|---|---|
| Python | 3.10+ |
| Node.js | 18+ |
| Docker Desktop | Latest |
| Git | Any |

---

### Step 1 — Clone the repository

```bash
git clone <repo-url>
cd SIH26
```

---

### Step 2 — Start the database

RailSetu uses **PostgreSQL with the TimescaleDB extension** for time-series telemetry. The database runs in Docker:

```bash
cd backend
docker compose up -d
```

This starts a `timescale/timescaledb:latest-pg16` container on port **5432**. The first startup automatically creates all tables and hypertables.

> **Note:** Wait ~10 seconds after this command before starting the backend, so Postgres is fully ready.

---

### Step 3 — Install Python dependencies

```bash
# Still in the backend/ directory
pip install -r requirements.txt
```

Key packages: `fastapi`, `uvicorn`, `sqlalchemy`, `psycopg2-binary`, `xgboost`, `torch`, `ortools`, `shapely`, `scikit-learn`, `python-jose`, `bcrypt`, `shap`.

---

### Step 4 — Start the backend API

```bash
uvicorn main:app --reload
```

- API: **http://localhost:8000**
- Interactive Swagger docs: **http://localhost:8000/docs**

---

### Step 5 — Seed demo user accounts

```bash
python seed_users.py
```

Creates the demo login accounts (Section Controller + 3 department users). Run once only.

---

### Step 6 — Install frontend dependencies and start the UI

```bash
cd ../frontend
npm install
npm run dev
```

Dashboard: **http://localhost:5173**

---

### Step 7 (Optional) — Load test telemetry data

```bash
# From the project root
python data/scripts/test_department_datasets_integration.py
```

Or upload manually via the web UI using the CSV files in `data/datasets/` (see [Section 4](#4-demo-accounts--test-data)).

---

### Environment Variables (optional)

For email notifications, create `backend/.env`:

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-app-password
```

If not set, email notifications are silently skipped; in-app notifications still work normally.

---

## 4. Demo Accounts & Test Data

### Login Credentials

| Role | Email | Password | What They Can Do |
|---|---|---|---|
| **Section Controller** (Admin) | `admin@railsetu.in` | `admin123` | Full pipeline control, Gantt scheduling, disruption management, corridor overview |
| **Civil Department** | `civil@railsetu.in` | `civil123` | Upload TMS track geometry data, view maintenance notifications & block letters |
| **Signalling Department** | `signalling@railsetu.in` | `signalling123` | Upload SMMS signal health data, view scheduling notifications |
| **Electrical Department** | `electrical@railsetu.in` | `electrical123` | Upload TDMS OHE data, view power block letters |

### Pre-built Test Datasets (in `data/datasets/`)

| File | Department | Records | What it tests |
|---|---|---|---|
| `data/datasets/civil_department_dataset.csv` | Civil / TMS | 10 | Track geometry defects → XGBoost risk scoring |
| `data/datasets/signalling_department_dataset.csv` | Signalling / SMMS | 120 | 24-step delay time series → GCN-LSTM prediction |
| `data/datasets/electrical_department_dataset.csv` | Electrical / TDMS | 9 | OHE mast telemetry → chainage resolution via mast map |
| `data/datasets/operating_department_dataset.csv` | Operating / COA | 8 | GPS train positions → Shapely spatial projection |
| `data/datasets/railsetu_master_dataset.csv` | All departments | 147 | Full corridor bulk ingest for complete demo |

**To upload via the web UI:**
1. Log in as a Department user → **Upload Data** → select the matching CSV from `data/datasets/` → **Upload and Ingest CSV**.
2. Log in as `admin@railsetu.in` → **Data Ingestion** → upload `railsetu_master_dataset.csv` → **Run Full Pipeline**.

---

## 5. System Architecture — Overview

```
Railway Sensor Data (TMS / SMMS / TDMS / COA)
               │
               ▼
    ┌─────────────────────┐
    │  Stage 1: Ingestion │  ← unified table, JSONB payload, TimescaleDB
    └─────────┬───────────┘
               │
               ▼
    ┌──────────────────────────┐
    │  Stage 2: Chainage Map   │  ← GPS / station / mast → chainage_km (Shapely)
    └─────────┬────────────────┘
               │
       ┌───────┴───────┐
       ▼               ▼
┌───────────┐   ┌────────────┐
│ Stage 3a  │   │ Stage 3b   │
│  XGBoost  │   │  GCN-LSTM  │  ← parallel ML predictions
│   Risk    │   │   Delay    │
└─────┬─────┘   └─────┬──────┘
       └───────┬───────┘
               ▼
    ┌────────────────────────┐
    │ Stage 4: Timetable     │  ← HAC clustering → maintenance windows
    └─────────┬──────────────┘
               ▼
    ┌────────────────────────┐
    │ Stage 5: CP-SAT        │  ← constraint solver (OR-Tools)
    └─────────┬──────────────┘
               ▼
    ┌────────────────────────┐
    │ Stage 6: VNS Bundling  │  ← joint-block creation across departments
    └─────────┬──────────────┘
               ▼
    ┌────────────────────────┐
    │ Stage 7: Human Review  │  ← Section Controller approves/rejects
    └─────────┬──────────────┘
               │
       ┌───────┴───────┐
      APPROVE        REJECT
       │                │
       ▼                └──► loops back to Stage 1 (full restart)
    ┌────────────────────────┐
    │ Stage 8: Execution     │  ← block letters, BDMS notification, email
    └─────────┬──────────────┘
               ▼
    ┌────────────────────────┐
    │ Stage 9: Monitoring    │  ← rolling-horizon re-optimization on disruption
    └────────────────────────┘
          │ (live disruption detected)
          └──► re-runs Stage 5 only (non-executed blocks only)
```

**Two roles, two views:**
- **Section Controller** — full pipeline, Gantt chart, SHAP explainability, What-If sandbox, disruption monitor.
- **Department users** — scoped to their own data: upload telemetry, view notifications, download block sanction letters.

---

## 6. The 9-Stage Pipeline — In Depth

### Stage 1 — Data Ingestion

**Purpose:** Receive raw telemetry from four source systems and land it in one normalized table.

**Source systems:**

| System | Full Name | Data Type |
|---|---|---|
| TMS | Track Management System | Defect logs, Track Quality Index (TQI) |
| SMMS | Signalling Maintenance Management System | Signal health, relay voltage, point machine currents |
| TDMS | Traction Distribution Management System | OHE contact wire wear, arcing telemetry |
| COA | Control Office Application | Live train GPS positions, timetables |

**Key design:** All four sources land in **one table** (`raw_ingestion_records`) with a flexible `JSONB payload` column for source-specific fields — avoids a sparse, mostly-NULL schema.

**Endpoints:**
- `POST /ingest/tms` · `POST /ingest/smms` · `POST /ingest/tdms` · `POST /ingest/coa` — per-source ingest
- `POST /ingest/csv` — bulk CSV upload (auto-detects source system per row)
- `GET /ingest/unprocessed` — fetch records not yet chainage-mapped

---

### Stage 2 — Location / Chainage Mapping

**Purpose:** Convert each record's location (GPS coordinates, station code, or mast ID) to a single **chainage_km** value — a linear kilometre marker along the track.

**Why this is essential:** A Civil track fracture (lat/lon), a Signalling relay drift (station code), and an Electrical OHE wear report (mast ID) at the same physical location arrive in three different formats. Without a shared coordinate system, cross-department co-location is undetectable.

**Implementation (`chainage.py`):**
- **GPS:** Shapely `LineString` project — true perpendicular projection onto the track centerline, not a nearest-node snap.
- **Station code:** lookup in `STATION_CHAINAGE_MAP`.
- **Mast ID:** lookup in `MAST_CHAINAGE_MAP`.
- **Failures** are non-crashing — unknown codes are stored in `chainage_error`; the record remains in the unprocessed queue.

**Endpoints:**
- `POST /chainage/process` — batch-process all unprocessed records (per-record commits)
- `GET /chainage/lookup` — standalone conversion utility

---

### Stage 3a — Risk Prediction (XGBoost)

**Purpose:** For each Civil/TMS track segment, predict the **probability of failure within 14 days**.

**Input features:** `tqi` (Track Quality Index), `gmt` (geometry measurement), `age_since_maint` (days), `temperature`.

**Output:** Failure probability (0–1) + derived `risk_level`:
- `low` → < 0.3  ·  `medium` → 0.3–0.7  ·  `high` → > 0.7

**Explainability:** SHAP TreeExplainer provides per-feature contribution values shown in the Section Controller UI — the human sees *why* a task was prioritized.

**Endpoints:**
- `POST /predict/risk` — run risk prediction
- `GET /predict/risk/shap/{record_id}` — SHAP explanation for a specific record

---

### Stage 3b — Delay Prediction (GCN-LSTM)

**Purpose:** Predict train delay propagation across the corridor given current network state.

**Model (PyTorch):**
- **GCN half:** models the rail network as a graph (stations = nodes, track links = edges); each station aggregates delay info from spatial neighbors.
- **LSTM half:** takes the sequence of graph states over a 12-step / 1-hour lookback window and forecasts future Expected Travel Time.

**Target accuracy:** ~19.5% MAPE (vs ~44% for non-network-aware methods).

**Endpoints:**
- `POST /predict/delay` — run delay prediction
- `GET /predict/delay/history` — fetch prediction history

---

### Stage 4 — Timetable Analysis (HAC Clustering / "Dailyzing")

**Purpose:** Compress a complex 7-day train timetable into a clean repeating daily pattern to expose reliable maintenance windows.

**Algorithm:**
1. **HAC Clustering** (Hierarchical Agglomerative, average linkage) groups trains with near-identical departure times. Tolerance τ = 15 min. Similarity: `cos³(π × |Tᵢ − Tⱼ| / 2τ)` — 1 at zero gap, 0 at the boundary; cubing sharpens cluster edges.
2. **Dailyzing:** each cluster collapses into one "always-runs virtual train." Gaps between virtual trains become candidate maintenance windows for Stage 5.

**Endpoints:**
- `POST /timetable/analyze` — run HAC clustering
- `GET /timetable/windows` — fetch identified maintenance windows

---

### Stage 5 — CP-SAT Constraint Optimization

**Purpose:** Assign exact start times and durations to maintenance tasks, minimizing delay impact while prioritizing high-risk tasks.

**Solver:** Google OR-Tools CP-SAT.

**Hard constraints:**
- No maintenance block may overlap with a scheduled train on the same chainage range.
- Minimum **safety headway** between block end and next train.
- **Crew shift limits** (max consecutive working hours).
- **Interlocking rules** (certain Signalling blocks need prior Civil clearance).
- Already-executed blocks are **permanently locked**.

**Objective:** Minimize total predicted delay × maximize high-risk task coverage (weighted sum).

**What-If Sandbox:** `POST /schedule/optimize/preview` — dry-run mode that returns a proposed schedule without committing it.

**Endpoints:**
- `POST /schedule/optimize` — run full CP-SAT optimization
- `POST /schedule/optimize/preview` — What-If dry-run
- `GET /schedule/pending` — fetch schedule awaiting review

---

### Stage 6 — Joint-Block Bundling (VNS)

**Purpose:** Merge co-located tasks from different departments into **joint blocks** — one coordinated closure instead of many separate ones.

**Algorithm:** Variable Neighborhood Search (VNS) with three move types:
- **Swap** — swap two tasks between blocks
- **Insert** — move a task from one block into another
- **SpeedChange** — adjust a block's working speed allocation

**Co-location detection:** Tasks within **500 m** on the chainage axis *and* with overlapping time windows are candidates. Union-Find ensures transitive merges (A+B, B+C bundleable → single joint A+B+C block).

**Endpoints:**
- `POST /schedule/bundle` — run VNS bundling

---

### Stage 7 — Field Section Controller Review

**Purpose:** Human checkpoint — nothing reaches execution without explicit Section Controller approval.

The Section Controller sees:
- **Gantt chart** of all scheduled blocks vs. train paths
- **SHAP explanations** — why each task was prioritized (not a black box)
- **Risk and delay scores** per block
- **What-If sandbox** to test adjustments before approving

**Endpoints:**
- `GET /schedule/pending` — fetch blocks awaiting review
- `POST /schedule/{id}/decision` — submit accept/reject with optional reason

---

### Stage 8 — Accept/Reject Decision Gate

**Accept path:**
- Block marked `executed` in the database.
- BDMS notification triggered (stubbed for hackathon; real integration would POST to Ministry's BDMS endpoint).
- **Block sanction letters** auto-generated as HTML documents.
- Email + in-app notifications sent to relevant departments.

**Reject path:**
- Rejection reason captured.
- A new record **re-inserted into Stage 1** with corrected parameters — a real pipeline restart, not just a status flag.

---

### Stage 9 — Monitoring & Rolling-Horizon Re-optimization

**Purpose:** Handle live disruptions (late-running trains, new critical defects) without restarting the whole pipeline.

**Trigger:** Train delay > 15 min (configurable) or new `critical` priority defect. Simulated via `POST /monitor/disruption`.

**Re-optimization scope:**
- Only Stage 5 (CP-SAT) re-runs.
- Only **not-yet-executed** blocks are rescheduled.
- In-progress and completed blocks are permanently locked.

> This is structurally different from the Stage 8 reject loop: reject is human-triggered and restarts *everything*; monitoring is system-triggered and re-solves only the *future* portion.

**Endpoints:**
- `POST /monitor/disruption` — report a live disruption
- `GET /monitor/status` — current monitoring state
- `GET /monitor/alerts` — active alert feed

---

## 7. Tech Stack

| Layer | Technology | Why |
|---|---|---|
| Backend | **FastAPI** (Python) | Async, auto-generates OpenAPI docs, type safety via Pydantic |
| ORM | **SQLAlchemy** | Supports TimescaleDB via raw SQL extensions |
| Database | **PostgreSQL + TimescaleDB** | Time-series hypertables for telemetry |
| Risk ML | **XGBoost + scikit-learn + SHAP** | Tabular data, high accuracy, native explainability |
| Delay ML | **PyTorch** (GCN-LSTM) | Graph + sequence modeling for network-aware delay propagation |
| Optimization | **Google OR-Tools CP-SAT** | Free, purpose-built for discrete scheduling |
| Geospatial | **Shapely** | GPS → chainage via true linear referencing |
| Auth | **JWT (HS256) + bcrypt** | Stateless, role-based (section_controller / department) |
| Frontend | **React 19 + TypeScript + Vite + Tailwind CSS** | Type-safe, fast HMR, modern toolchain |
| Infra | **Docker Compose** | Single-command database setup |
| Model training | **Google Colab** (not in repo) | Free GPU; models exported as files and served by the backend |

---

## 8. Repository Layout

```
SIH26/
├── README.md                          ← you are here
├── .gitignore
│
├── docs/
│   └── RAILSETU_ARCHITECTURE.md       ← deep technical reference (all 9 stages, design decisions)
│
├── data/
│   ├── DATASETS_GUIDE.md              ← CSV datasets documentation
│   ├── datasets/                      ← pre-built telemetry CSV files
│   │   ├── civil_department_dataset.csv        (10 records — TMS track geometry)
│   │   ├── electrical_department_dataset.csv   (9 records  — TDMS OHE mast)
│   │   ├── operating_department_dataset.csv    (8 records  — COA GPS positions)
│   │   ├── signalling_department_dataset.csv   (120 records — SMMS delay series)
│   │   ├── railsetu_master_dataset.csv         (147 records — all departments)
│   │   └── railsetu_sample_dataset.csv         (5 records  — minimal sample)
│   └── scripts/
│       ├── generate_department_datasets.py     ← dataset generation script
│       └── test_department_datasets_integration.py  ← end-to-end integration tests
│
├── logs/                              ← runtime logs (gitignored)
│   ├── uvicorn.log
│   └── uvicorn_err.log
│
├── backend/
│   ├── main.py                        ← FastAPI app — all routes, startup lifecycle
│   ├── auth.py                        ← JWT auth & role-based authorization
│   ├── database.py                    ← Postgres + TimescaleDB session setup
│   ├── models.py                      ← SQLAlchemy ORM models
│   ├── schemas.py                     ← Pydantic request/response schemas
│   ├── chainage.py                    ← Stage 2: GPS/station/mast → chainage_km
│   ├── risk_model.py                  ← Stage 3a: XGBoost risk prediction + SHAP
│   ├── delay_model.py                 ← Stage 3b: GCN-LSTM delay prediction
│   ├── timetable_service.py           ← Stage 4: HAC clustering & dailyzing
│   ├── scheduler.py                   ← Stage 5: CP-SAT optimization
│   ├── bundler.py                     ← Stage 6: VNS joint-block bundling
│   ├── pipeline.py                    ← Pipeline orchestrator (Stages 2→3a→3b)
│   ├── notifications.py               ← SMTP email + in-app notification service
│   ├── letters.py                     ← Block sanction letter generator (HTML)
│   ├── seed_users.py                  ← Demo account provisioning
│   ├── seed_delay.py                  ← Delay seed data loader
│   ├── docker-compose.yml             ← TimescaleDB container definition
│   ├── requirements.txt               ← Python dependencies
│   ├── services/                      ← DB-driven ML service layer
│   ├── models/                        ← Trained model files (risk_model_2.json, delay_model.pt)
│   ├── tests/                         ← Pytest test suite
│   │   ├── test_auth.py
│   │   ├── test_csv_upload.py
│   │   ├── test_e2e_pipeline.py
│   │   └── test_upload.csv
│   ├── db/
│   │   └── railflow.db                ← SQLite dev database (local only, gitignored)
│   └── logs/
│       └── uvicorn.log                ← backend runtime log (gitignored)
│
└── frontend/
    ├── index.html
    ├── vite.config.ts
    ├── tailwind.config.js
    └── src/
        ├── api/client.ts              ← Typed API client with JWT support
        ├── contexts/AuthContext.tsx   ← Auth context & role-gating provider
        ├── pages/
        │   ├── LoginPage.tsx
        │   ├── admin/                 ← 8 pages: Overview, Ingestion, Chainage,
        │   │                              Risk, Delay, Scheduling, Disruptions, Pipeline
        │   └── department/            ← 3 pages: Upload, Notifications, Letters
        ├── components/                ← Shared UI components
        └── types/                     ← TypeScript type definitions
```

---

## 9. API Reference

Full interactive API: **http://localhost:8000/docs** (Swagger UI, available when backend is running).

| Group | Base Path | Description |
|---|---|---|
| Ingestion | `/ingest/` | Per-source and CSV bulk ingest |
| Chainage | `/chainage/` | GPS/station/mast → chainage conversion |
| Risk prediction | `/predict/risk` | XGBoost risk scores + SHAP |
| Delay prediction | `/predict/delay` | GCN-LSTM delay forecasts |
| Timetable | `/timetable/` | HAC clustering, maintenance windows |
| Scheduling | `/schedule/` | CP-SAT optimize, bundle, review, decision |
| Pipeline | `/pipeline/run` | One-click Stages 2→3a→3b orchestration |
| Monitoring | `/monitor/` | Disruptions, re-optimization, alerts |
| Notifications | `/notifications/` | In-app notification feed |
| Auth | `/auth/` | Login, token refresh |

---

## 10. Key Design Decisions

| Decision | Rationale |
|---|---|
| **One `raw_ingestion_records` table, not four** | Each source has completely different fields. JSONB payload avoids a sparse mostly-NULL schema or constant migrations. |
| **Composite PK `(id, ingested_at)`** | TimescaleDB requires the partition column to be part of the primary key on a hypertable. Single-column `id` PK silently breaks `create_hypertable()`. |
| **Chainage mapping before ML** | Cross-department co-location detection is impossible without a shared spatial coordinate system. Stage 2 is a prerequisite for everything downstream. |
| **Models trained in Colab, served by backend** | Free GPU; keeps training experimentation entirely separate from production-serving code. |
| **Synthetic training data (disclosed)** | No public dataset matches the required tabular structure for Indian Railways. Synthetic-but-calibrated data is standard practice when disclosed clearly. |
| **CP-SAT over Gurobi/PuLP/etc.** | Free, no license friction, well-suited to discrete scheduling, matches the reference blueprint. |
| **Fixed priority order for VNS (not Q-learning)** | Full RL-based operator selection is a legitimate stretch goal but not achievable in hackathon scope — documented explicitly as future work. |
| **Two structurally different feedback loops** | A *rejected* schedule (Stage 8 → Stage 1) needs a full restart with human-corrected input. A *live disruption* (Stage 9 → Stage 5) only needs the future schedule re-solved. Conflating them would be too slow or unsafe. |

---

## 11. What Makes RailSetu Unique

CP-SAT, XGBoost, and PyTorch are commodity tools — that's expected. The differentiation is in **what problem they're pointed at and how they're combined**:

1. **Cross-department joint-block bundling** — most scheduling systems solve one department in isolation. RailSetu's core contribution is recognizing and algorithmically solving the *cross-department coordination problem*.

2. **The constraint model itself** — encoding real operational rules (safety headways, deteriorating maintenance time, crew shift limits, interlocking dependencies) into CP-SAT is the hard, valuable work. The solver is a blank tool until that's done.

3. **Informed optimization via dual ML** — CP-SAT solves a far better-informed problem because chainage unification + parallel XGBoost risk + GCN-LSTM delay predictions feed into it, versus naive "raw timetable → solver" approaches.

4. **Rolling-horizon re-optimization** — most scheduling demos are one-shot. RailSetu re-solves the live schedule on disruptions without touching in-progress blocks.

5. **Human-in-the-loop with AI explainability** — SHAP-backed transparency at Stage 7 directly addresses real-world adoption trust. The Section Controller sees *why* the AI prioritized each task.

---

## Further Reading

- **[docs/RAILSETU_ARCHITECTURE.md](docs/RAILSETU_ARCHITECTURE.md)** — complete technical architecture, every design decision with full rationale, build status for all 9 stages.
- **[data/DATASETS_GUIDE.md](data/DATASETS_GUIDE.md)** — details on the CSV telemetry datasets and how to use them for testing.
- **[http://localhost:8000/docs](http://localhost:8000/docs)** — live interactive API documentation (backend must be running).

---

*Team TrackForce · Smart India Hackathon 2026 · SIH26027*
