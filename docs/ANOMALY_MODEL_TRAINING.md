# Rainfall anomaly model training

The unsupervised training runner is `backend/scripts/train_anomaly_models.py`.
It does not create drought labels or claim that an anomaly is a drought event.

From the repository root, after installing `backend/requirements.txt`:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m scripts.train_anomaly_models `
  --input data\drought\processed\maharashtra_rainfall.csv `
  --output-dir backend\data\ml\rainfall-anomaly
```

The repository currently includes the district-level CSV above, covering 36
districts. When the 421-cell RF25 export is available, pass its path instead;
the runner accepts both `.csv` and `.csv.gz` inputs.

The input must contain `observation_date` and `rainfall_mm`, plus either
`region_id`, `grid_cell_id`, or `latitude` and `longitude`. The runner derives
7-, 14-, and 30-day rainfall totals, consecutive dry days, and annual rainfall
anomalies. It writes `isolation_forest.joblib`, `autoencoder.joblib`,
`training_scores.csv`, and `metadata.json` to the output directory.

Use `--contamination`, `--dry-threshold-mm`, and `--random-state` to record
different training choices in `metadata.json`. The generated artifacts are
intended for the later model-comparison API and are not committed by this
change.

## Next-day rainfall prediction

Train the predictive model with:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m scripts.train_rainfall_forecaster `
  --input data\drought\processed\maharashtra_rainfall.csv `
  --output-dir backend\data\ml\rainfall-forecast
```

This predicts the next day’s rainfall amount for each district using recent
rainfall lags, rolling averages, and seasonal position. It uses a time-based
holdout split and writes `rainfall_forecaster.joblib`,
`forecast_test_predictions.csv`, and `forecast_metadata.json`. The dashboard
exposes it at `/api/drought/forecast` and displays its held-out MAE. The current
short dataset makes this a baseline that needs more historical years before
operational use.

## Optional Groq assistant

The assistant works with a retrieval-only fallback by default. To enable Groq
generation locally, install the requirements and set the key in your terminal;
do not put it in source code, `.env` files committed to Git, or chat messages:

```powershell
$env:GROQ_API_KEY = 'paste-your-new-key-here'
$env:GROQ_MODEL = 'openai/gpt-oss-120b'
```

Restart the backend after setting the variables. The assistant will use Groq
through its OpenAI-compatible endpoint while preserving retrieved source links.