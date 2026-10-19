# Drought API

All routes are mounted below `/api/drought` and are included in FastAPI OpenAPI documentation.

- `GET /health`: component and dataset status.
- `GET /regions`: regions represented by loaded observations.
- `GET /overview`: coverage, latest date, and category counts. Empty values mean no verified observations are loaded.
- `GET /regions/{region_id}`: observations and rule-based assessments for one region; returns 404 when unavailable.
- `GET /regions/{region_id}/history`: same verified historical observations and assessments for a region.
- `GET /regions/{region_id}/anomalies`: explicit `not_trained` response until an autoencoder artifact is trained.
- `POST /assess`: validate and assess one observation. Required fields are `region_id` and `observation_date`; environmental fields are optional and never invented.
- `POST /explain`: explain an existing assessment using retrieved evidence or explicitly report that no evidence matched.
- `GET /sources`: dataset source metadata and verification status.
- `GET /model-status`: baseline, classifier, autoencoder, and RAG availability.

The API does not expose secrets or internal tracebacks. `POST /assess` uses Pydantic validation and returns a structured method, indicators, evidence, and limitations.
