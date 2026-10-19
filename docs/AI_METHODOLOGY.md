# AI methodology

## Indicators

Rainfall deficit is `(rainfall_mm - rainfall_normal_mm) / rainfall_normal_mm * 100`, when a non-zero normal is supplied. A rolling 30-record rainfall sum is calculated within each region. Soil moisture and NDVI anomalies are accepted as already-derived inputs; the application does not silently derive them from unrelated weather data.

## Baseline assessment

The current assessment is a transparent rule baseline, not a validated ML model and not a forecast. A rainfall deficit at or below -50 contributes two points; -25 to -50 contributes one. Soil-moisture anomaly at or below -2 contributes two points, and a negative anomaly contributes one. NDVI anomaly at or below -0.2 contributes one. Scores map to Low (0), Watch (1–2), and High (3+). Records without indicators return `No assessment`.

These thresholds are engineering baselines requiring domain review and evaluation against authoritative reference data. An anomaly is not automatically a drought declaration.

## Autoencoder

The optional sklearn MLP autoencoder standardizes training features, learns reconstruction, and sets the threshold to the 95th percentile of training reconstruction error. It is not trained or evaluated in the repository. The threshold is therefore absent until a real reference dataset is supplied.

## Supervised ML and evaluation

A classifier is intentionally pending because no machine-readable drought-reference labels were verified. Once labels exist, training must use temporal or grouped splits, an untouched test set, balanced accuracy, class precision/recall/F1, and a confusion matrix. No metrics are fabricated.

## Retrieval and generation

The local retriever uses TF-IDF over documents with title and source URL metadata. The fallback refuses to invent evidence when the index is empty. Any future LLM must explain a structured assessment rather than change its score or category, and must preserve retrieved source links.

## Limitations

Current outputs are historical assessments of supplied records, not future forecasts, official declarations, crop-loss estimates, or irrigation schedules. Spatial aggregation, QA filtering, and reference-label validation remain pending external data access.
