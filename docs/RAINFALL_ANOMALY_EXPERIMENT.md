# Rainfall anomaly experiment

## Purpose and data

This is a reproducible, unsupervised experiment on IMD RF25 daily rainfall at the **grid-cell/day** level. It is separate from the existing rule-based drought assessment and does not make district-level predictions.

The runner reads `data/drought/processed/maharashtra_rf25_grid.csv.gz` and its adjacent `.manifest.json`. It checks the compressed-file SHA-256, row and grid-cell counts, missing-value count, rainfall units, source-year/date agreement, unique grid-cell/date keys, dates, coordinates, and non-negative finite observed rainfall. It stops with an error if provenance or validation fails; missing rainfall remains missing. Dataset and generated artifacts are ignored by Git.

## Features

All features are computed independently per grid cell after chronological sorting:

| Feature | Definition |
| --- | --- |
| `rainfall_mm` | Original daily rainfall in millimeters, retained unchanged. |
| `rainfall_7d_mm`, `rainfall_14d_mm`, `rainfall_30d_mm` | Rolling sums including the observation date, requiring all 7, 14, or 30 consecutive daily rainfall observations. |
| `consecutive_dry_days` | Current run length for observed dates at or below **1.0 mm/day**. The threshold is an operational heuristic, not an official drought definition. Rain above it resets the count; missing rainfall or a date gap interrupts the run. |
| `rainfall_anomaly_365d_mm` | Current daily rainfall minus the mean rainfall over the **preceding 365 consecutive observed days**, excluding the current day. This is strictly past-only and requires a complete 365-day reference. |

A missing date starts a new segment. Missing rainfall is never filled with zero. Rolling sums and annual-reference anomalies are unavailable until their complete windows exist; all features must be present and finite for a row to be used by the model. Rows without sufficient feature history are counted and excluded, not imputed into synthetic observations. Anomaly values describe short-record rainfall anomalies, not validated long-term climatological drought events.

## Temporal design and preprocessing

The partition is fixed by date, not randomized by row:

| Split | Dates |
| --- | --- |
| Train | 2024-01-01 through 2024-12-31 |
| Validation | 2025-01-01 through 2025-06-30 |
| Test | 2025-07-01 through the dataset's final date |

Only eligible observations enter a split. The imputer, scaler, Isolation Forest, anomaly threshold, and baseline thresholds are fitted from training observations only. Validation and test are report-only; neither is used for model or threshold selection.

The fitted preprocessing pipeline uses median imputation, standard scaling, and an Isolation Forest. In this experiment eligible feature rows are complete by construction, so imputation does not convert missing history into valid input. Scores are the estimator's continuous `score_samples` values (lower means more anomalous); the binary flag is a separate comparison against the training-only Isolation Forest threshold. The model uses 200 trees, `max_samples="auto"`, contamination 0.05, seed 42, and all available CPU workers. Sensitivity is reported at 2.5%, 5%, and 10% training-score quantiles without changing the primary threshold.

## Baseline

For each cell, flag an observation if its 7-day rainfall total is **at or below that cell's training-period 5th percentile**. The percentile is calculated from eligible 2024 training observations. The inclusive comparison is intentional for a discrete, zero-heavy rainfall series: tied values can make the baseline flag substantially more than 5% of observations. Both the baseline and Isolation Forest are evaluated on exactly the same eligible rows in each split.

This is a transparent reference rule, not a ground-truth label. Its threshold is not a long-term climatology, and low weekly rainfall may be normal in a season or location. Baseline/model agreement measures consistency only.

## Reproduction and outputs

From the repository root in PowerShell:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m scripts.train_rainfall_anomaly
```

Optional `--dataset` and `--artifact-dir` arguments allow explicit local paths. The default ignored artifact directory is `data/drought/artifacts/rainfall_anomaly/` and contains:

- `rainfall_isolation_forest.joblib`: fitted pipeline, feature names, threshold, baseline thresholds, split dates, parameters, preprocessing description, and library versions.
- `rainfall_anomaly_results.json`: validated dataset summary, feature and split counts, baseline and model metrics, score distributions, threshold sensitivity, artifact paths, and runtime/reproducibility details.
- `rainfall_anomaly_summary.md`: concise generated results summary.

Use `app.services.anomaly.rainfall_model.infer_rainfall_anomalies(frame, model_path)` for local inference. Supply raw rainfall history for the grid cells of interest, not just an isolated day: rolling features need prior observations, and the annual anomaly needs 365 complete prior days. Insufficient rows are returned with a missing score and nullable flag. Malformed dates, duplicate cell-days, invalid coordinates, non-finite rainfall, and negative rainfall raise an explicit validation error. Only load a model artifact produced by this trusted local experiment.

## Interpretation and limitations

There are no independent drought labels. Do not interpret anomaly flags or baseline agreement as precision, recall, F1, ROC-AUC, or drought-prediction accuracy. Anomalous rainfall patterns are **not equivalent to confirmed drought events**. The record covers only three years, spatial grid cells and adjacent days are dependent, and an unsupervised model detects unusual feature combinations rather than drought impact. Validation/test results are temporal comparisons, not independent scientific ground truth.
