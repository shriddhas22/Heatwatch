# Maharashtra Drought Intelligence

This feature branch adds a distinct drought-intelligence application alongside the existing HeatWatch project. It validates environmental observations, calculates transparent indicators, and returns a rule-based assessment only when supplied data supports one.

## Current scope

- FastAPI routes under `/api/drought` with a truthful empty-data response.
- CSV/Excel validation and a separate validated importer for IMD RF25 gridded NetCDF.
- Rainfall-deficit and rolling-rainfall feature engineering for district observations.
- Transparent Low/Watch/High baseline, clearly marked as rule-based.
- Optional sklearn autoencoder implementation, untrained and unevaluated.
- Local TF-IDF retrieval with source metadata and deterministic no-evidence fallback; no knowledge documents are indexed.
- Dataset assessment and methodology documentation under `docs/`.

The RF25 importer has generated a separate 2023-2025 gridded state-boundary subset. It does not produce district observations or load them into the API. The 2026 district CSV is a distinct dataset and is not present in this checkout. No drought labels or model metrics are fabricated. See [docs/DATASET_ASSESSMENT.md](docs/DATASET_ASSESSMENT.md) for sources and limits.

## Import the historical gridded rainfall

Raw files are kept outside Git under `data/drought/raw/`; processed files under `data/drought/processed/` are also ignored. To restore the source files from a Downloads folder and rerun processing from the repository root:

```powershell
Copy-Item "$HOME\Downloads\RF25_ind2023_rfp25.nc" data/drought/raw/
Copy-Item "$HOME\Downloads\RF25_ind2024_rfp25.nc" data/drought/raw/
Copy-Item "$HOME\Downloads\RF25_ind2025_rfp25.nc" data/drought/raw/
.\.venv\Scripts\python.exe backend/scripts/import_imd_gridded_rainfall.py --input-dir data/drought/raw
```

The importer validates the NetCDF schema and writes `data/drought/processed/maharashtra_rf25_grid.csv.gz` plus a JSON provenance manifest. The current output contains 461,416 grid-cell/day rows (421 cell centers × 1,096 dates). Cell centers are selected inside the state ADM1 polygon; no area-weighted or district aggregation is performed. See the manifest for input hashes and validation summaries.

The separate 2026 district CSV importer remains available when its input file is supplied. It writes `maharashtra_rainfall.csv` and is the only file currently read by the district-level API.

## Run locally

From the repository root:

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --app-dir backend
```

The API documentation is available at `http://127.0.0.1:8000/docs`. Run the frontend from `frontend` with `npm install` and `npm run dev`, then set `NEXT_PUBLIC_API_URL` when the API is not on its default URL.

Run backend tests with:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

District spatial aggregation remains blocked until the district GeoJSON's authoritative provenance, coordinate system, names, and compatibility are verified. Temperature GRD processing, ML training/evaluation, and authoritative document indexing are also pending. The new NetCDF grid subset does not resolve these tasks.
