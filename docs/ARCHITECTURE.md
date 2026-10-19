# Drought Intelligence architecture

The feature branch adds a separate Drought Intelligence surface without replacing HeatWatch routes or tables.

```mermaid
flowchart TD
  S[Verified environmental files] --> P[CSV/Excel validation]
  P --> F[Feature engineering]
  F --> R[Transparent rule baseline]
  F --> A[Optional sklearn autoencoder]
  R --> API[FastAPI /api/drought]
  A --> API
  D[Authoritative documents] --> G[Local TF-IDF retriever]
  G --> API
  API --> UI[Next.js Drought Intelligence dashboard]
```

`backend/app/services/drought/preprocessing.py` validates dates, region identifiers, numeric values, and supported formats. `feature_engineering.py` derives rainfall deficit and rolling rainfall only from supplied values. `risk_assessment.py` returns a transparent rule-based category and limitations.

`backend/app/services/anomaly/autoencoder.py` contains a saveable sklearn MLP autoencoder. It is implemented but untrained in this repository. `backend/app/services/rag/` provides provenance-preserving local retrieval and a deterministic no-evidence fallback; no paid LLM is required.

The current API is file/data independent and returns an honest empty state until verified observations are imported. Large model binaries are not stored in SQLite.
