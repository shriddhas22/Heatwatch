# Rainfall Anomaly Detection and Pattern Analysis
### *Autonomous ML Rainfall Anomaly Detection, Short-Horizon Forecasting & Climate Intelligence Platform*

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-1.0.0-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-14.2-black?logo=next.js&logoColor=white)](https://nextjs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.2-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Tests](https://img.shields.io/badge/Tests-49%2F49%20Passing-brightgreen?logo=pytest&logoColor=white)](tests/)
[![Architecture](https://img.shields.io/badge/Architecture-Local--First-orange)](#system-architecture)
[![Academic](https://img.shields.io/badge/Academic-KJS--CES--01-blue)](#academic-attribution--disclaimer)

---

## 1. Executive Summary

**Rainfall Anomaly Detection and Pattern Analysis** is an integrated, local-first operational intelligence and predictive decision support platform engineered for climate extremes and precipitation dynamics across India, with deep-dive capabilities for the **36 administrative districts of Maharashtra**.

The platform bridges numerical weather modeling, synthetic real-time telemetry, historical gridded rainfall datasets, unsupervised machine learning, natural language processing, and automated multi-lingual advisory workflows into an executive operations console.

Designed with zero external cloud lock-in, the system runs 100% locally with persistent SQLite storage, deterministic test seeds, and resilient offline fallbacks.

---

## 2. Platform Capabilities

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                      RAINFALL ANOMALY DETECTION & PATTERN ANALYSIS CONSOLE                       │
├──────────────────────────┬──────────────────────────┬────────────────────────────────────────────┤
│ 🛰️ Live AWS Network      │ 🗺️ Maharashtra Heat Map │ 🧪 Unsupervised Anomaly Lab                │
│ Real-time SSE telemetry  │ Interactive 36-district  │ Dual-model detection (Isolation Forest     │
│ across 30 weather        │ Leaflet choropleth with  │ + Deep MLP Autoencoder) on 972 historical  │
│ stations & heat index    │ Open-Meteo cached feed   │ IMD daily rainfall observations            │
├──────────────────────────┼──────────────────────────┼────────────────────────────────────────────┤
│ 🌧️ Next-Day Forecaster   │ 📢 Advisory Studio       │ 💬 Social Sentiment Radar                  │
│ Scikit-Learn regressor   │ Multi-lingual generation │ 72,000+ historical Twitter archive         │
│ with temporal lag models │ (English/Hindi/Marathi)  │ analyzed with VADER sentiment & token      │
│ (Held-out MAE: 2.64mm)   │ with 3-tier approvals    │ frequency extraction                       │
├──────────────────────────┴──────────────────────────┴────────────────────────────────────────────┤
│ 🤖 Grounded Climate Assistant (RAG): Context-grounded Q&A using local TF-IDF/BM25 + Groq fallback │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### Key Modules:
1. **Executive Command Center**: Click the live weather ticker to choose a station and view the latest Open-Meteo model temperature for its coordinates over Server-Sent Events; the ticker reports unavailable data rather than inventing readings when the weather service cannot be reached. Includes instant KPI triage cards (extreme heat alerts, critical station count, social sentiment index) and quick-action triggers.
2. **Geospatial District Heat Map**: Interactive Leaflet vector choropleth mapping all 36 Maharashtra districts using representative coordinates. Includes a 5-minute thread-safe in-memory TTL cache to prevent upstream rate limits.
3. **Automatic Weather Station (AWS) Network**: Full matrix of 30 synthetic AWS stations with 420 observations, live search, and status filtering (Active / Maintenance / Inactive).
4. **Unsupervised Rainfall Anomaly Lab**:
   - **Isolation Forest**: Flags multidimensional spatial-temporal precipitation outliers.
   - **Deep MLP Autoencoder**: Reconstructs rainfall patterns and flags structural deviations based on high reconstruction error.
   - **Interactive 60-Day Timeline**: Clickable daily distribution with dual-model agreement consensus.
5. **Next-Day Rainfall ML Forecaster**: Supervised baseline predicting next-day district precipitation using temporal lag features and seasonal indicators (held-out test MAE: ~2.64 mm).
6. **Automated Advisory Studio**: Stakeholder-targeted early-warning bulletins (Farmers, Outdoor Workers, Disaster Response Teams) with multi-lingual generation (English, Hindi, Marathi) and workflow state transitions (`Draft` → `Approved` → `Disseminated`).
7. **Social Perception & Sentiment Monitor**: Ingests and processes 72,000+ historical records from the heatwave Twitter search archive using VADER 3.3.2 NLP sentiment scoring and token frequency extraction.
8. **Grounded Climate Knowledge Assistant**: RAG-based domain assistant retrieving facts from verified IMD/NDMA guidelines. Discloses missing evidence truthfully; optional Groq LLM accelerator available.

---

## 3. System Architecture

```mermaid
flowchart TB
    subgraph Data Layer
        OM[Open-Meteo API<br/>NWP Weather Models]
        IMD[IMD RF25 Gridded<br/>Rainfall Observations]
        TW[Historical Social Media<br/>Twitter Archive 72K+ Rows]
        SYN[Deterministic Seed Engine<br/>Stations, Users, Advisories]
    end

    subgraph Backend Core [FastAPI · Port 8000]
        CACHE[(5-Min In-Memory TTL Cache<br/>ThreadPoolExecutor)]
        DB[(SQLite Persistent Storage<br/>backend/data/heatwatch.db)]
        
        API_W[Weather Service<br/>/weather/*]
        API_ST[Station & Telemetry API<br/>/stations, /observations]
        API_ADV[Advisory Engine<br/>Jinja2 Multilingual Templates]
        API_SOC[Social NLP Engine<br/>VADER Sentiment & Tokens]
        SSE[SSE Stream Emitters<br/>/stream/stations, /stream/social]
    end

    subgraph Intelligence & ML Engine
        IF[Isolation Forest<br/>Spatial-Temporal Outliers]
        AE[Deep MLP Autoencoder<br/>Reconstruction Error Loss]
        REG[Next-Day Rainfall Forecaster<br/>Lag Features · MAE 2.64mm]
        RAG[Grounded Climate QA<br/>TF-IDF / BM25 + Groq LLM]
    end

    subgraph Frontend Application [Next.js 14 · Port 3000]
        UI_CC[Command Center & KPI Triage]
        UI_MAP[Interactive Leaflet Choropleths]
        UI_LAB[Unsupervised Anomaly Lab & Timeline]
        UI_ADV[Advisory Studio Console]
        UI_SOC[Social Sentiment Radar]
        UI_AI[Grounded Climate Assistant]
    end

    OM --> CACHE --> API_W
    IMD --> IF & AE & REG
    SYN --> DB --> API_ST & API_ADV
    TW --> API_SOC

    API_W & API_ST & API_ADV & API_SOC & SSE --> Frontend Application
    IF & AE & REG & RAG --> Frontend Application
```

---

## 4. Technology Stack

| Layer | Technologies | Purpose |
|---|---|---|
| **Frontend Platform** | Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS | High-performance reactive web application |
| **Geospatial & Visuals** | Leaflet, OpenStreetMap, Lucide Icons | Vector GeoJSON choropleths, AWS station mapping |
| **Styling & Theme** | Vanilla CSS (`dashboard.css`), CSS Glassmorphism | Dark executive operations UI with live pulsing indicators |
| **Backend REST API** | FastAPI, Uvicorn, Pydantic V2 | Asynchronous endpoints, OpenAPI Swagger docs |
| **Real-time Streaming**| Server-Sent Events (SSE) via Starlette EventSourceResponse | Live AWS station telemetry & social pulse streams |
| **Persistent Storage** | SQLite via SQLAlchemy ORM | Zero-setup relational database (`heatwatch.db`) |
| **Machine Learning** | Scikit-Learn, PyTorch, Joblib, NumPy, Pandas | Isolation Forest, MLP Autoencoder, Rainfall Regressor |
| **Natural Language Processing** | VADER Sentiment, Jinja2, TF-IDF / BM25 | Sentiment classification, advisory templating, RAG retrieval |
| **LLM Acceleration** | Optional Groq API (`openai/gpt-oss-120b`) | Accelerated conversational synthesis with local fallback |
| **Testing & Quality** | PyTest, Jest, React Testing Library | Full test coverage (45 backend unit/integration tests) |

---

## 5. Repository Structure

```
AAI_mini_project/
├── backend/                       # Python FastAPI Backend
│   ├── app/
│   │   ├── api/                   # Route handlers (drought, stations, advisories, etc.)
│   │   ├── models/                # SQLAlchemy ORM models (Station, Advisory, User, etc.)
│   │   ├── schemas/               # Pydantic request/response schemas
│   │   ├── services/              # Business logic (weather_service, anomaly, rag, drought)
│   │   ├── auth.py                # Local JWT authentication & PBKDF2 hashing
│   │   ├── config.py              # Application settings & environment variables
│   │   ├── db.py                  # Database connection & session management
│   │   └── main.py                # FastAPI entry point & route registration
│   ├── data/                      # Local database & trained ML models
│   │   ├── heatwatch.db           # SQLite database (auto-generated by seed_db)
│   │   └── ml/                    # Serialized models (.joblib) & evaluation scores
│   ├── scripts/                   # Training & data ingestion utilities
│   │   ├── train_anomaly_models.py       # Trains Isolation Forest & Autoencoder
│   │   ├── train_rainfall_forecaster.py  # Trains Next-Day Rainfall forecaster
│   │   ├── import_heatwave_twitter.py    # Imports Twitter workbook archive
│   │   └── import_imd_rainfall.py        # Ingests IMD gridded rainfall
│   ├── simulators/                # Deterministic seed data generator
│   │   └── seed_db.py             # Seeds stations, observations, forecasts, users
│   └── requirements.txt           # Python backend dependencies
├── data/                          # Processed environmental datasets
│   └── drought/processed/         # IMD Maharashtra 36-district historical rainfall
├── docs/                          # Comprehensive technical documentation
│   ├── AI_METHODOLOGY.md          # Machine learning formulation & training details
│   ├── ANOMALY_MODEL_TRAINING.md  # Step-by-step model training guide
│   ├── API.md                     # Complete REST & SSE endpoint reference
│   ├── ARCHITECTURE.md            # In-depth system architecture & diagrams
│   ├── DATASET_ASSESSMENT.md      # Environmental dataset verification & provenance
│   ├── IMPLEMENTATION_PLAN.md     # Original academic project specification
│   └── IMPLEMENTATION_STATUS.md   # Current status across all services
├── frontend/                      # Next.js 14 Frontend Application
│   ├── app/                       # Next.js App Router
│   │   ├── assessments/           # Historical drought risk assessment explorer
│   │   ├── districts/             # 36 Maharashtra district breakdown page
│   │   ├── sources/               # Technical provenance, datasets, and models
│   │   ├── dashboard.css          # Executive dark operations styling
│   │   ├── globals.css            # Base Tailwind and typography rules
│   │   ├── layout.tsx             # Root layout with metadata and fonts
│   │   └── page.tsx               # 8-tab operations platform with live SSE
│   ├── components/                # Modular React visual components
│   │   ├── MaharashtraDistrictHeatMap.tsx # Leaflet district choropleth
│   │   ├── MaharashtraWeatherMap.tsx      # Leaflet AWS station map
│   │   ├── HistoricalWeatherChart.tsx     # ECharts time-series explorer
│   │   └── SocialAnalysis.tsx             # VADER sentiment dashboard
│   ├── public/geo/                # Maharashtra district GeoJSON boundaries
│   └── package.json               # Node.js dependencies and build scripts
├── tests/                         # PyTest Test Suite (45 automated tests)
│   ├── test_backend.py            # Core FastAPI route tests
│   ├── test_drought_intelligence.py # Drought assessment and validation tests
│   ├── test_model_comparison.py   # Anomaly detection accuracy & overlap tests
│   ├── test_model_comparison_api.py # Comparison API endpoint validation
│   ├── test_rainfall_anomaly.py   # Isolation Forest evaluation tests
│   ├── test_rainfall_autoencoder.py # Autoencoder reconstruction tests
│   └── test_social_analysis.py    # VADER NLP scoring & token tests
├── .gitignore                     # Git exclusion rules
└── README.md                      # This comprehensive documentation
```

---

## 6. Quickstart Guide

### Prerequisites
- **Python 3.11** (Required for Torch CPU / Scikit-Learn wheels)
- **Node.js 18+** & **npm**

### Step 1: Environment Setup

Clone the repository and navigate to the project directory:

```powershell
# Windows (PowerShell)
python -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt

# Linux / macOS
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

### Step 2: Database Initialization & Seeding

Seed the SQLite database with 30 automatic weather stations, 420 observations, regional forecasts, sample advisories, users, and social sentiment records:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m simulators.seed_db
```

*(Optional)* If you have the 192 historical Twitter search workbooks in `data/social/Twitter/List/`, import all 72,000+ records:
```powershell
.\.venv\Scripts\python.exe -m scripts.import_heatwave_twitter
```

### Step 3: Train Machine Learning Models *(Pre-trained models included)*

To retrain the Isolation Forest, Autoencoder, and Next-Day Rainfall Forecaster:

```powershell
# Train Dual Anomaly Models (Isolation Forest + Autoencoder)
.\.venv\Scripts\python.exe -m scripts.train_anomaly_models `
  --input data\drought\processed\maharashtra_rainfall.csv `
  --output-dir backend\data\ml\rainfall-anomaly

# Train Next-Day Rainfall Forecaster
.\.venv\Scripts\python.exe -m scripts.train_rainfall_forecaster `
  --input data\drought\processed\maharashtra_rainfall.csv `
  --output-dir backend\data\ml\rainfall-forecast
```

### Step 4: Launch the Services

Open two terminal windows:

#### Terminal 1 — Backend (FastAPI):
```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
*API Swagger Documentation: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)*

#### Terminal 2 — Frontend (Next.js):
```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```
*Web Application: [http://localhost:3000](http://localhost:3000)*

---

## 7. Preconfigured Demo Accounts

Role-based access control (RBAC) with signed JSON Web Tokens (JWT):

| Role | Username | Password | Privileges |
|---|---|---|---|
| **Lead Meteorologist** | `meteorologist@heatwatch.demo` | `password123` | Draft advisories, run ML inference, view telemetry |
| **System Administrator** | `admin@heatwatch.demo` | `admin123` | Full access, user management, approve & disseminate advisories |
| **Public Observer** | `viewer@heatwatch.demo` | `viewer123` | Read-only access to maps, public advisories, and social radar |

---

## 8. Verification & Test Suite

The platform includes a rigorous automated test suite validating data ingestion, ML accuracy, API responses, and edge cases.

```powershell
# Run the complete Python test suite
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m pytest tests -q
# Result: 45 passed in ~7.9s (100% pass rate)

# Validate Next.js production build and TypeScript types
npm --prefix frontend run build
# Result: ✓ Compiled successfully, 0 lint/type errors, 7/7 static routes prerendered
```

---

## 9. API Reference Overview

Detailed documentation for all routes is maintained in [docs/API.md](docs/API.md).

| Category | Route | Method | Description |
|---|---|---|---|
| **Health** | `/health` | `GET` | Service & database connectivity check |
| **Stations** | `/stations` | `GET` | List all 30 automatic weather stations |
| **Observations** | `/observations` | `GET` | Station readings with heat index calculations |
| **Live Stream** | `/stream/stations` | `GET` | Server-Sent Events (SSE) live station telemetry |
| **Weather** | `/weather/districts` | `GET` | Near-real-time Open-Meteo weather for 36 districts |
| **Advisories** | `/advisories/generate` | `POST` | Generate rule/model-guided early warning advisory |
| **Advisory Review** | `/advisories/{id}/review` | `POST` | State transition (Approved / Disseminated / Rejected) |
| **Social Overview**| `/social/overview` | `GET` | VADER sentiment breakdown & top keywords |
| **Drought Overview**| `/api/drought/overview` | `GET` | Observation counts & IMD category breakdowns |
| **Anomaly Timeline**| `/api/drought/model-comparison/timeline` | `GET` | 60-day rainfall series with dual-model anomaly flags |
| **Rainfall Forecast**| `/api/drought/forecast` | `GET` | Next-day district rainfall prediction & MAE metric |
| **Climate Assistant**| `/api/drought/assistant` | `POST` | Context-grounded Q&A via RAG retrieval & Groq |

---

## 10. Academic Attribution & Disclaimer

- **Academic Context**: Developed for the **K J Somaiya Institute of Technology (KJS-CES-01)** curriculum in Advanced Artificial Intelligence and Data Visualization.
- **Data Attributions**:
  - Current numerical weather forecasts provided by [Open-Meteo](https://open-meteo.com/) under CC BY 4.0.
  - Historical gridded precipitation references adapted from [India Meteorological Department (IMD)](https://mausam.imd.gov.in/) RF25 gridded rainfall models.
  - Social media research corpus compiled from historical public heatwave discussions (2010–2017).
- **Disclaimer**: Rainfall Anomaly Detection and Pattern Analysis is an academic research demonstration platform. Machine learning outputs, anomaly flags, and synthetic telemetry are designed for technical evaluation and decision-support simulation. They must **not** be used as a substitute for official meteorological bulletins issued by the India Meteorological Department (IMD) or emergency instructions from the National Disaster Management Authority (NDMA).

---

## 11. License

This project is licensed under the **MIT License** — see the repository files for details.
