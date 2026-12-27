# HeatWatch — Climate Analytics & Environmental Monitoring Platform

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104.1-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-14.2-black?logo=next.js&logoColor=white)](https://nextjs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.2-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Backend Tests](https://img.shields.io/badge/Backend%20Tests-118%20Passing-brightgreen?logo=pytest&logoColor=white)](tests/)
[![Frontend Tests](https://img.shields.io/badge/Frontend%20Tests-7%20Passing-brightgreen?logo=jest&logoColor=white)](frontend/__tests__/)

**HeatWatch** is a full-stack climate analytics and environmental monitoring platform built for **Maharashtra's 36 districts**. It brings together historical gridded rainfall analysis, district-level heatwave screening, unsupervised rainfall anomaly detection, interactive geospatial maps, and an AI-assisted environmental advisory workflow.

---

## Key Features

- **District-Level Heatwave Screening:** Screens all 36 Maharashtra districts using 3-day Open-Meteo daily maximum temperatures (`Tmax`) against a provisional `1991–2020` reanalysis baseline using IMD coastal and plains criteria.
- **Historical Rainfall Analytics (`/rainfall`):** Explores 3 years (`2023–2025`) of daily, monthly, seasonal (IMD seasons), and annual rainfall totals derived from IMD RF25 gridded data.
- **Rainfall Anomaly Detection:** Compares unsupervised **Isolation Forest** and **Autoencoder** models alongside a rule-based baseline to flag unusual rainfall patterns.
- **Interactive District Maps & Weather Monitoring:** Displays live district temperature, heatwave screening status, and spatial rainfall coverage using interactive Leaflet choropleth maps and ECharts visualizations.
- **District Comparison & Dry-Spell Explorer:** Compares rainfall metrics across multiple districts over a shared date range, tracks consecutive dry days (`<= 1.0 mm`), highlights heavy/very heavy rainfall events, and supports filtered CSV export.
- **AI Environmental Information Assistant:** Answers climate and district analytics questions using local TF-IDF/BM25 retrieval over reference guidance with optional Groq LLM synthesis.
- **Environmental Advisory Studio:** Supports drafting, reviewing, approving, and disseminating multi-lingual (`en`, `hi`, `mr`) stakeholder advisories backed by SQLite.

---

## Project Highlights

- **36 Maharashtra districts** covered across live weather, heatwave screening, and historical rainfall analytics.
- **461,416 historical IMD RF25 observations** across **421 grid cells** (`0.25° × 0.25°`, `2023–2025`).
- **39,456 district-level daily rainfall records** generated via deterministic area-weighted spatial aggregation with explicit spatial quality flags.
- **7 historical rainfall analytics API endpoints** (`/api/rainfall/historical/*`) with Pydantic validation and in-memory caching.
- **118 passing backend tests** (`pytest`) and **7 passing frontend tests** (`Jest` + React Testing Library).
- **Successful Next.js production build** (`next build`) across all application routes.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | Next.js 14, React 18, TypeScript, Tailwind CSS |
| **Backend** | Python, FastAPI, Uvicorn, Pydantic |
| **Data Analysis** | Pandas, NumPy, SciPy |
| **Machine Learning** | Scikit-learn, PyTorch |
| **Database** | SQLite, SQLAlchemy |
| **Visualization** | ECharts (`echarts-for-react`), Leaflet |
| **AI / Retrieval** | TF-IDF RAG, Optional Groq API |
| **Data Sources** | IMD Gridded/District Rainfall, Open-Meteo API |

---

## Data Sources

- **IMD RF25 Historical Rainfall (`2023–2025`):** Daily `0.25° × 0.25°` gridded rainfall (`mm`) aggregated to 36 Maharashtra districts using WGS 84 Albers Equal-Area Conic polygon intersection.
- **IMD District Daily Rainfall (`2026` sample):** 27-day district rainfall records (`972` rows) powering the live model-comparison and short-horizon forecasting views.
- **Open-Meteo Weather & Archive APIs:** Near-real-time district weather (`temperature_2m`, `humidity`, `wind_speed`, `surface_pressure`), 3-day daily `Tmax`, and a provisional `1991–2020` ERA5 `Tmax` baseline.
- **Geospatial Boundaries:** Maharashtra state and 36-district GeoJSON boundaries ([frontend/public/geo/](frontend/public/geo/)).
- **Demonstration Data:** Seeded station telemetry, 7-day regional outlook cards, and default social sentiment posts in SQLite are synthetic demonstration datasets.

---

## How It Works

1. **Data Collection & Spatial Processing:** Historical IMD RF25 gridded rainfall (`421` cells) is clipped and area-weighted against district polygons to produce `39,456` daily district records with spatial coverage metadata.
2. **Backend Analytics & Screening:** FastAPI services compute summary, monthly, seasonal, annual, and comparison metrics, while the heatwave engine screens daily `Tmax` against the provisional baseline and ML services score rainfall anomalies.
3. **API Serving:** Validated REST and Server-Sent Event (SSE) endpoints expose historical rainfall, live weather, heatwave screening, model comparison, and advisory workflows.
4. **Interactive Visualization:** The Next.js dashboard renders Leaflet district maps, ECharts time-series and seasonal comparisons, dry-spell explorers, and CSV exports.
5. **Decision Support:** The RAG Copilot and Advisory Studio combine retrieved guidance and district analytics to support stakeholder communication.

---

## Installation and Setup

### Prerequisites
- **Python 3.11+**
- **Node.js 18+** and **npm**

### 1. Clone the Repository
```bash
git clone <repository-url>
cd HeatWatch
```

### 2. Backend Setup & Startup
```bash
# Create and activate a virtual environment
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

# Install backend dependencies
pip install -r backend/requirements.txt

# Optional: configure Groq API key for LLM synthesis
cp backend/.env.example backend/.env
# Edit backend/.env and set GROQ_API_KEY=<your-key>

# Start the FastAPI server
PYTHONPATH=backend uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

*(On Windows PowerShell, set the module path before starting Uvicorn: `$env:PYTHONPATH="backend"; python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload`.)*

### 3. Frontend Setup & Startup
```bash
cd frontend
npm install
npm run dev
```

- **Web Application:** `http://localhost:3000`
- **Historical Rainfall Dashboard:** `http://localhost:3000/rainfall`
- **Interactive API Docs (Swagger):** `http://127.0.0.1:8000/docs`

### 4. Running Tests & Production Build
```bash
# Backend tests (from repository root with PYTHONPATH=.;backend)
pytest tests/ -q

# Frontend tests & production build (from frontend/)
npm test -- --watchAll=false
npm run build
```

---

## Limitations

- **Three-Year Rainfall Window:** Historical RF25 coverage is currently `2023–2025` only and does not represent a 30-year climatological baseline or drought index (SPI/SPEI).
- **Provisional Temperature Baseline:** The `1991–2020` `Tmax` baseline is derived from Open-Meteo reanalysis rather than official IMD station normals.
- **Screening Indicators Only:** Heatwave outputs are screening indicators and not official IMD heatwave declarations.
- **Unsupervised Anomaly Detection:** Rainfall Isolation Forest and Autoencoder models have no independent ground-truth drought labels; model agreement reflects descriptive consistency rather than prediction accuracy.
- **Spatial Coverage Caveats:** Due to `0.25°` grid resolution and excluded offshore/out-of-state cells, `Mumbai City` (`19.01%` coverage) is a single-cell coastal proxy, while `Mumbai Suburban` (`58.22%`) and `Nandurbar` (`68.26%`) have partial border coverage.
- **Demonstration Modules:** The 30-station AWS network, 7-day regional heatwave outlook, and default social sentiment feed use synthetic demonstration data.

---

## Future Scope

- Extend the IMD RF25 historical archive beyond 3 years to support multi-decade climatological baselines and standardized precipitation indices.
- Refine the anomaly detection pipeline to separate wet-extreme events from within-monsoon dry spells using seasonally normalized features.
- Verify and document upstream licensing for the district GeoJSON boundary file or replace it with an officially licensed administrative dataset.
- Add automated scheduled ingestion for live IMD district rainfall updates.
