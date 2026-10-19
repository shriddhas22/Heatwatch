# Rainfall Autoencoder experiment

## Purpose and separation

This is a separate CPU-based, unsupervised rainfall-anomaly experiment. It reuses the existing IMD RF25 cell/day dataset, gap-aware six-feature engineering, and fixed chronological split. It does not change or retrain the Isolation Forest, rule-based drought assessment, API, or frontend. The saved Isolation Forest is loaded only to report overlap on the identical eligible test observations.

## Data, features, and temporal design

Input and manifest:

- `data/drought/processed/maharashtra_rf25_grid.csv.gz`
- `data/drought/processed/maharashtra_rf25_grid.csv.gz.manifest.json`

The experiment reuses `app.services.anomaly.rainfall_features.FEATURE_COLUMNS`, `add_rainfall_features`, and `chronological_splits`; feature calculations and missing-window rules are unchanged. The six inputs are daily rainfall, 7/14/30-day complete rolling rainfall sums, consecutive dry days (the existing operational threshold is <=1 mm/day), and rainfall relative to the preceding 365 consecutive observed days. Only complete finite feature rows are eligible.

| Split | Dates | Use |
|---|---|---|
| Train | 2024-01-01–2024-12-31 | Fit `StandardScaler`, Autoencoder weights, and the error threshold |
| Validation | 2025-01-01–2025-06-30 | Report-only; no early stopping or tuning |
| Test | 2025-07-01–2025-12-31 | Final report-only evaluation with the frozen model and threshold |

## Model and anomaly rule

The network is a compact `6 -> 4 -> 2 -> 4 -> 6` feed-forward Autoencoder, with ReLU activations in the encoder/decoder hidden layers and a linear output. The six features are standardized with a `StandardScaler` fit on training rows only. Training minimizes mean squared error across the six standardized features, using CPU PyTorch, Adam, a fixed epoch count, and a deterministic training data order seed. Validation is not used for training decisions.

Each row receives a **mean squared reconstruction error** over its six standardized features. A larger error is treated as more anomalous. The flag threshold is the **95th percentile of training reconstruction errors**, calculated from training errors only; an observation is flagged only when its error is strictly greater than that threshold. It is not a calibrated probability, and a nominal percentile does not guarantee the same flag rate on future data.

Python, NumPy, and PyTorch seeds are set to 42 by default. Configuration and Python, NumPy, pandas, scikit-learn, and PyTorch versions are saved with the model metadata. CPU execution and `num_workers=0` are fixed for reproducibility. The runner always writes to the dedicated Autoencoder artifact directory; it has no output-path override.

## Training and outputs

From the repository root in PowerShell:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m scripts.train_rainfall_autoencoder
```

The runner rejects output paths that overlap the Isolation Forest artifact directory. All default outputs are separate and ignored under `data/drought/artifacts/rainfall_autoencoder/`:

- `rainfall_autoencoder.pt`: model state dictionary.
- `rainfall_autoencoder_preprocessing.joblib`: training-fitted scaler.
- `rainfall_autoencoder_metadata.json`: features, architecture, threshold, split dates, training configuration, seeds, and package versions.
- `rainfall_autoencoder_results.json`: counts, validation/test reconstruction-error distributions, flags, and comparison with Isolation Forest on the same test rows.
- `rainfall_autoencoder_summary.md`: concise generated summary.

Use `app.services.anomaly.rainfall_autoencoder.infer_rainfall_autoencoder(frame, artifact_dir)` for inference. Provide raw rainfall history, not an isolated day; feature history is required. Rows lacking complete history are returned unscored with a nullable flag. Invalid dates, coordinates, duplicate cell-days, non-finite or negative rainfall raise validation errors. Only load model artifacts from this trusted local experiment.

## Interpretation and limitations

No independent drought labels are available. Reconstruction errors and Isolation Forest overlap describe unusual rainfall feature patterns and method agreement only; they do not establish precision, recall, F1, ROC-AUC, or drought-prediction accuracy. Anomalous rainfall patterns are not confirmed drought events. A three-year record, spatial and temporal dependence, and seasonal rainfall patterns limit interpretation. This experiment is exploratory, not a validated climatological drought detector.
