# HeatWatch India

HeatWatch India is a local-first heatwave intelligence MVP for the KJS-CES-01 academic use case. It combines reproducible synthetic station observations, regional forecasts, social listening, advisory workflow, analytics, and a responsive Next.js operations dashboard. The current weather endpoint uses near-real-time data from Open-Meteo numerical weather models, not physical sensors.

## Quick start on Windows

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m simulators.seed_db

# terminal 1
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# terminal 2
npm --prefix frontend install
npm --prefix frontend run dev
```

Open http://localhost:3000. API documentation is available at http://localhost:8000/docs.

The seed is deterministic and can be rerun safely. It creates the SQLite database at `backend/data/heatwatch.db`, 30 stations, 420 observations, 35 forecasts, 2,439 social posts, and sample users/advisories/audit data. Demo logins are `meteorologist@heatwatch.demo` / `password123`, `admin@heatwatch.demo` / `admin123`, and `viewer@heatwatch.demo` / `viewer123`.

## API surface

- `GET /health`, `GET /stations`, `GET /observations`, `GET /forecasts`, `GET /weather/current`
- `GET /social/posts`, `GET /analytics/summary`, `GET /advisories`
- `POST /auth/login`, `POST /advisories/generate`, `POST /advisories/{id}/review`
- `GET /stream/stations` and `GET /stream/social` (Server-Sent Events)

The backend path is resolved from the module location, so the same commands work from either the repository root or `backend` (with `PYTHONPATH` set to the appropriate directory). Authentication uses local PBKDF2 hashes and signed JWTs; this is intentionally a demo-only setup.

## Validation

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m pytest tests -q
npm --prefix frontend run build
```

The dashboard includes Command Center, Watch, Analytics, AI Models, AWS Network, Social, Advisory Studio, and Reports / About views. Model predictions, geographic rendering, and social data are synthetic demonstrations and should not be used for operational or medical decisions.
