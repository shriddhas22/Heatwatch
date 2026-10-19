"""Explain the saved rainfall experiment without fitting or changing its model."""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services.anomaly.rainfall_features import (  # noqa: E402
    FEATURE_COLUMNS,
    add_rainfall_features,
    chronological_splits,
)
from app.services.anomaly.rainfall_model import load_model_bundle  # noqa: E402
from scripts.train_rainfall_anomaly import (  # noqa: E402
    DEFAULT_ARTIFACT_DIR,
    DEFAULT_DATASET,
    load_and_validate_dataset,
)

COLORS = {
    "baseline_only": "#d97706",
    "if_only": "#2563eb",
    "both": "#9333ea",
    "neither": "#94a3b8",
}
FEATURE_LABELS = {
    "rainfall_mm": "Daily rainfall",
    "rainfall_7d_mm": "7-day total",
    "rainfall_14d_mm": "14-day total",
    "rainfall_30d_mm": "30-day total",
    "consecutive_dry_days": "Dry-day run",
    "rainfall_anomaly_365d_mm": "365-day rainfall anomaly",
}


def _svg_start(title: str, width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#1f2937}.grid{stroke:#e5e7eb;stroke-width:1}.axis{stroke:#64748b;stroke-width:1.2}.small{font-size:12px}.label{font-size:14px}.title{font-size:20px;font-weight:bold}</style>',
        f'<text x="36" y="34" class="title">{html.escape(title)}</text>',
    ]


def _text(x: float, y: float, value: str, *, css: str = "small", anchor: str = "middle") -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" class="{css}" text-anchor="{anchor}">'
        f"{html.escape(value)}</text>"
    )


def _write_svg(path: Path, elements: list[str]) -> None:
    path.write_text("\n".join([*elements, "</svg>"]) + "\n", encoding="utf-8")


def _flag_groups_plot(counts: dict[str, int], destination: Path) -> None:
    width, height = 920, 340
    elements = _svg_start("Test-set agreement: baseline and Isolation Forest", width, height)
    left, top, chart_width, row_height = 180, 92, 590, 48
    maximum = max(counts.values())
    order = ("baseline_only", "if_only", "both", "neither")
    labels = {
        "baseline_only": "Baseline only",
        "if_only": "Isolation Forest only",
        "both": "Both",
        "neither": "Neither",
    }
    for tick in np.linspace(0, maximum, 6):
        x = left + chart_width * tick / maximum
        elements.append(f'<line x1="{x:.1f}" y1="{top-10}" x2="{x:.1f}" y2="{top+row_height*4-8}" class="grid"/>')
        elements.append(_text(x, top + row_height * 4 + 18, f"{tick:,.0f}"))
    for index, key in enumerate(order):
        y = top + index * row_height
        count = counts[key]
        bar_width = chart_width * count / maximum
        elements.append(_text(left - 12, y + 19, labels[key], anchor="end", css="label"))
        elements.append(
            f'<rect x="{left}" y="{y}" width="{bar_width:.2f}" height="25" rx="3" fill="{COLORS[key]}">'
            f"<title>{labels[key]}: {count:,}</title></rect>"
        )
        elements.append(_text(left + bar_width + 38, y + 19, f"{count:,}", anchor="start", css="label"))
    elements.append(_text(left + chart_width / 2, height - 20, "Eligible test observations"))
    _write_svg(destination, elements)


def _score_histogram_plot(frame: pd.DataFrame, threshold: float, destination: Path) -> None:
    width, height = 920, 410
    elements = _svg_start("Saved Isolation Forest scores on the test period", width, height)
    left, right, top, bottom = 84, 880, 76, 332
    scores = frame["anomaly_score"].to_numpy(dtype=float)
    edges = np.linspace(float(scores.min()), float(scores.max()), 49)
    centers = (edges[:-1] + edges[1:]) / 2
    group_order = ("neither", "baseline_only", "if_only", "both")
    histograms = {
        group: np.histogram(
            frame.loc[frame["flag_class"].eq(group), "anomaly_score"], bins=edges
        )[0]
        for group in group_order
    }
    max_count = max(sum(histograms[group][index] for group in group_order) for index in range(len(centers)))
    chart_height = bottom - top
    score_min, score_max = float(edges[0]), float(edges[-1])
    for tick in np.linspace(0, max_count, 5):
        y = bottom - chart_height * tick / max_count
        elements.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" class="grid"/>')
        elements.append(_text(left - 8, y + 4, f"{tick:,.0f}", anchor="end"))
    bin_width = (right - left) / len(centers)
    for index, center in enumerate(centers):
        total_height = 0.0
        for group in group_order:
            count = int(histograms[group][index])
            if not count:
                continue
            bar_height = chart_height * count / max_count
            x = left + index * bin_width
            y = bottom - total_height - bar_height
            elements.append(
                f'<rect x="{x:.2f}" y="{y:.2f}" width="{bin_width+0.2:.2f}" height="{bar_height:.2f}" fill="{COLORS[group]}">'
                f"<title>{group}, score bin centered at {center:.4f}: {count:,}</title></rect>"
            )
            total_height += bar_height
    threshold_x = left + (threshold - score_min) / (score_max - score_min) * (right - left)
    elements.append(f'<line x1="{threshold_x:.1f}" y1="{top}" x2="{threshold_x:.1f}" y2="{bottom}" stroke="#111827" stroke-width="2" stroke-dasharray="6,5"/>')
    elements.append(_text(min(max(threshold_x, left + 74), right - 74), top - 10, f"flag threshold {threshold:.3f}", css="small"))
    for tick in np.linspace(score_min, score_max, 6):
        x = left + (tick - score_min) / (score_max - score_min) * (right - left)
        elements.append(f'<line x1="{x:.1f}" y1="{bottom}" x2="{x:.1f}" y2="{bottom+5}" class="axis"/>')
        elements.append(_text(x, bottom + 21, f"{tick:.2f}"))
    elements.append(f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" class="axis"/>')
    elements.append(_text((left + right) / 2, height - 14, "Isolation Forest score_samples (lower = more anomalous)"))
    legend_y = 55
    legend_x = left
    labels = {
        "neither": "Neither",
        "baseline_only": "Baseline only",
        "if_only": "Isolation Forest only",
        "both": "Both",
    }
    for group in group_order:
        elements.append(f'<rect x="{legend_x}" y="{legend_y-11}" width="12" height="12" fill="{COLORS[group]}"/>')
        elements.append(_text(legend_x + 18, legend_y, labels[group], anchor="start"))
        legend_x += 175 if group == "if_only" else 118
    _write_svg(destination, elements)


def _feature_shift_plot(shifts: dict[str, float], destination: Path) -> None:
    width, height = 920, 410
    elements = _svg_start("Features associated with test Isolation Forest flags", width, height)
    elements.append(_text(36, 58, "Median(flagged) − median(unflagged), in full-test feature IQRs", anchor="start"))
    left, right, top, row_height = 278, 860, 92, 43
    low = min(-1.0, min(shifts.values()) - 0.3)
    high = max(1.0, max(shifts.values()) + 0.5)
    zero_x = left + (0 - low) / (high - low) * (right - left)
    elements.append(f'<line x1="{zero_x:.1f}" y1="{top-10}" x2="{zero_x:.1f}" y2="{top+row_height*6-8}" class="axis"/>')
    for index, (key, value) in enumerate(shifts.items()):
        y = top + index * row_height
        x = left + (value - low) / (high - low) * (right - left)
        elements.append(_text(left - 12, y + 18, FEATURE_LABELS[key], anchor="end", css="label"))
        start = min(zero_x, x)
        elements.append(f'<rect x="{start:.1f}" y="{y}" width="{max(1.0, abs(x-zero_x)):.1f}" height="23" rx="3" fill="#2563eb"/>')
        elements.append(_text(x + (8 if value >= 0 else -8), y + 17, f"{value:+.2f}", anchor="start" if value >= 0 else "end"))
    for tick in np.linspace(low, high, 6):
        x = left + (tick - low) / (high - low) * (right - left)
        elements.append(f'<line x1="{x:.1f}" y1="{top+row_height*6-7}" x2="{x:.1f}" y2="{top+row_height*6-2}" class="axis"/>')
        elements.append(_text(x, top + row_height * 6 + 17, f"{tick:.1f}"))
    _write_svg(destination, elements)


def _monthly_plot(monthly: dict[str, dict[str, list[float]]], destination: Path) -> None:
    width, height = 920, 390
    elements = _svg_start("Flag rates by calendar month", width, height)
    elements.append(_text(36, 58, "Training and test rates use the same saved model threshold; baseline uses saved cell thresholds.", anchor="start"))
    left, right, top, bottom = 80, 850, 92, 312
    max_rate = 1.0
    for tick in np.arange(0, max_rate + 0.001, 0.1):
        y = bottom - (tick / max_rate) * (bottom - top)
        elements.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" class="grid"/>')
        elements.append(_text(left - 9, y + 4, f"{tick:.0%}", anchor="end"))
    months = list(range(7, 13))
    x_values = np.linspace(left, right, len(months))
    for x, month in zip(x_values, months):
        elements.append(_text(float(x), bottom + 21, pd.Timestamp(2025, month, 1).strftime("%b")))
    series = (
        ("train_baseline", "Training baseline", "#d97706"),
        ("test_baseline", "Test baseline", "#fbbf24"),
        ("train_if", "Training Isolation Forest", "#1d4ed8"),
        ("test_if", "Test Isolation Forest", "#60a5fa"),
    )
    for key, label, color in series:
        values = monthly[key]["rates"]
        points = [
            (
                float(x),
                bottom - min(value, max_rate) / max_rate * (bottom - top),
            )
            for x, value in zip(x_values, values)
        ]
        point_string = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        elements.append(f'<polyline points="{point_string}" fill="none" stroke="{color}" stroke-width="2.5"/>')
        for (x, y), rate in zip(points, values):
            elements.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}"><title>{label}: {rate:.2%}</title></circle>')
    legend_positions = [(80, 350), (275, 350), (470, 350), (690, 350)]
    for (key, label, color), (x, y) in zip(series, legend_positions):
        elements.append(f'<line x1="{x}" y1="{y-4}" x2="{x+22}" y2="{y-4}" stroke="{color}" stroke-width="3"/>')
        elements.append(_text(x + 28, y, label, anchor="start"))
    _write_svg(destination, elements)


def _feature_summary(
    test: pd.DataFrame,
) -> tuple[dict[str, Any], dict[str, float]]:
    flagged = test["if_flag"]
    summaries: dict[str, Any] = {}
    shifts: dict[str, float] = {}
    for feature in FEATURE_COLUMNS:
        positive = test.loc[flagged, feature]
        negative = test.loc[~flagged, feature]
        iqr = float(test[feature].quantile(0.75) - test[feature].quantile(0.25))
        median_shift = float(positive.median() - negative.median())
        summaries[feature] = {
            "flagged": {
                "count": int(len(positive)),
                "p10": float(positive.quantile(0.10)),
                "q25": float(positive.quantile(0.25)),
                "median": float(positive.median()),
                "q75": float(positive.quantile(0.75)),
                "p90": float(positive.quantile(0.90)),
            },
            "not_flagged": {
                "count": int(len(negative)),
                "q25": float(negative.quantile(0.25)),
                "median": float(negative.median()),
                "q75": float(negative.quantile(0.75)),
            },
            "median_difference": median_shift,
            "test_iqr": iqr,
            "median_difference_in_test_iqrs": median_shift / iqr if iqr else None,
        }
        shifts[feature] = median_shift / iqr if iqr else 0.0
    return summaries, shifts


def _representatives(test: pd.DataFrame) -> pd.DataFrame:
    rows: list[pd.Series] = []
    for group in ("baseline_only", "if_only", "both"):
        members = test.loc[test["flag_class"].eq(group)]
        if members.empty:
            continue
        if len(members) == 1:
            chosen = members.iloc[0]
        else:
            target = float(members["anomaly_score"].median())
            chosen = members.iloc[(members["anomaly_score"] - target).abs().argmin()]
        row = chosen.copy()
        row["diagnostic_group"] = group
        rows.append(row)
    columns = [
        "diagnostic_group",
        "grid_cell_id",
        "observation_date",
        "latitude",
        "longitude",
        *FEATURE_COLUMNS,
        "anomaly_score",
        "baseline_threshold_mm",
        "baseline_flag",
        "if_flag",
    ]
    return pd.DataFrame(rows).loc[:, columns]


def _markdown_report(
    results: dict[str, Any],
    diagnostic: dict[str, Any],
    representatives: pd.DataFrame,
) -> str:
    baseline_thresholds = diagnostic["baseline_thresholds_mm"]
    train = diagnostic["training_baseline"]
    test = diagnostic["test"]
    score = test["score_distribution"]
    feature = diagnostic["if_flagged_feature_comparison"]
    monthly = diagnostic["monthly_rates"]
    lines = [
        "# Rainfall anomaly diagnostics",
        "",
        "Descriptive diagnostics of the saved experiment. The saved Isolation Forest was loaded for scoring; it was not refit, retuned, or given changed thresholds.",
        "",
        "## Why the methods disagree",
        "",
        f"- Each cell's 2024 training 5th percentile of 7-day rainfall is **{baseline_thresholds['min']:.1f}–{baseline_thresholds['max']:.1f} mm** (median {baseline_thresholds['median']:.1f} mm); {baseline_thresholds['zero_cells']}/{baseline_thresholds['cells']} thresholds are exactly 0 mm.",
        f"- Because the baseline uses `7-day total <= threshold`, its effective rule is **zero observed rainfall in the current and preceding six days**. The 7-day totals were zero for {train['zero_7d_count']:,}/{train['observations']:,} eligible training rows ({train['zero_7d_rate']:.2%}), producing {train['baseline_flagged']:,} inclusive flags ({train['baseline_flag_rate']:.2%}). This exceeds 5% because many values tie at the quantile.",
        f"- Test 7-day totals were zero for {test['zero_7d_count']:,}/{test['observations']:,} rows ({test['zero_7d_rate']:.2%}); the baseline flagged {test['baseline_flagged']:,} ({test['baseline_flag_rate']:.2%}).",
        "- The Isolation Forest does not apply a low-rainfall rule. It scores six jointly scaled features against 2024 training patterns; lower `score_samples` values are more anomalous. The saved threshold remains the 2024 contamination-derived threshold.",
        f"- Test flags: {test['baseline_only']:,} baseline-only, {test['if_only']:,} Isolation-Forest-only, {test['both']:,} both, and {test['neither']:,} neither. Their different targets explain the near-zero overlap; agreement is not detection accuracy.",
        f"- Monthly test rates show the contrast: in July to September, the model flags {min(monthly['test_if']['rates'][:3]):.1%} to {max(monthly['test_if']['rates'][:3]):.1%} while the baseline flags {min(monthly['test_baseline']['rates'][:3]):.1%} to {max(monthly['test_baseline']['rates'][:3]):.1%}; in November to December, the baseline flags {min(monthly['test_baseline']['rates'][4:]):.1%} to {max(monthly['test_baseline']['rates'][4:]):.1%}, while the model flags {min(monthly['test_if']['rates'][4:]):.1%} to {max(monthly['test_if']['rates'][4:]):.1%}. The same seasonal separation is visible in the training period.",
        "",
        "## Test score distribution",
        "",
        f"- Threshold: **{test['score_threshold']:.8f}**; lower scores are flagged.",
        f"- Min {score['min']:.4f}; p01 {score['p01']:.4f}; p05 {score['p05']:.4f}; median {score['median']:.4f}; p95 {score['p95']:.4f}; p99 {score['p99']:.4f}; max {score['max']:.4f}.",
        f"- The model flagged {test['if_flagged']:,}/{test['observations']:,} test observations ({test['if_flag_rate']:.2%}), versus approximately 5% on its training period. This is a temporal distribution result, not evidence of model accuracy.",
        "",
        "## Feature patterns among model flags",
        "",
        f"Among test IF flags, median daily rainfall was {feature['rainfall_mm']['flagged']['median']:.2f} mm versus {feature['rainfall_mm']['not_flagged']['median']:.2f} mm for unflagged rows; median 7-day totals were {feature['rainfall_7d_mm']['flagged']['median']:.2f} versus {feature['rainfall_7d_mm']['not_flagged']['median']:.2f} mm; median 30-day totals were {feature['rainfall_30d_mm']['flagged']['median']:.2f} versus {feature['rainfall_30d_mm']['not_flagged']['median']:.2f} mm.",
        f"The median 365-day daily-rainfall anomaly was {feature['rainfall_anomaly_365d_mm']['flagged']['median']:.2f} mm among flagged rows versus {feature['rainfall_anomaly_365d_mm']['not_flagged']['median']:.2f} mm otherwise. Median dry-day run lengths were {feature['consecutive_dry_days']['flagged']['median']:.0f} versus {feature['consecutive_dry_days']['not_flagged']['median']:.0f} days.",
        "",
        "These are univariate descriptions of rows selected by a multivariate model—not feature importances or causal explanations. The positive rainfall/rolling-total/anomaly differences show that this fitted model's flags are associated with unusually wet feature combinations in this test period, not just low rainfall. Isolation Forest does not expose native feature importances here.",
        "",
        "| Feature | Flagged median (p25–p75) | Unflagged median (p25–p75) | Median shift / test IQR |",
        "|---|---:|---:|---:|",
    ]
    for key in FEATURE_COLUMNS:
        item = feature[key]
        a, b = item["flagged"], item["not_flagged"]
        unit = " days" if key == "consecutive_dry_days" else " mm"
        lines.append(
            f"| `{key}` | {a['median']:.2f}{unit} ({a['q25']:.2f}–{a['q75']:.2f}) | "
            f"{b['median']:.2f}{unit} ({b['q25']:.2f}–{b['q75']:.2f}) | "
            f"{item['median_difference_in_test_iqrs']:+.2f} |"
        )
    lines.extend(
        [
            "",
            "## Representative test observations",
            "",
            "Baseline-only and IF-only examples are chosen as the member closest to that group’s median IF score; the overlap is the only overlapping observation. These are examples, not hand-picked validation cases.",
            "",
            "| Group | Cell | Date | Rain (mm) | 7d (mm) | 14d (mm) | 30d (mm) | Dry run (days) | 365d anomaly (mm) | IF score |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for _, row in representatives.iterrows():
        lines.append(
            f"| {row['diagnostic_group']} | {row['grid_cell_id']} | "
            f"{row['observation_date'].date().isoformat()} | {row['rainfall_mm']:.2f} | "
            f"{row['rainfall_7d_mm']:.2f} | {row['rainfall_14d_mm']:.2f} | "
            f"{row['rainfall_30d_mm']:.2f} | {row['consecutive_dry_days']:.0f} | "
            f"{row['rainfall_anomaly_365d_mm']:.2f} | {row['anomaly_score']:.4f} |"
        )
    lines.extend(
        [
            "",
            "## Plots",
            "",
            "- `flag_groups.svg`: test observations by mutually exclusive agreement group.",
            "- `score_distribution.svg`: saved-model score distribution by group and saved flag threshold.",
            "- `feature_medians.svg`: flagged-minus-unflagged median differences scaled by each feature's test IQR.",
            "- `monthly_flag_rates.svg`: train/test monthly rates under the unchanged thresholds.",
            "",
            "## Interpretation limits",
            "",
            "There are no independent drought labels. These results do not measure precision, recall, F1, ROC-AUC, or drought-prediction accuracy. Anomalous rainfall patterns are not confirmed drought events. Only three years are available; spatial/temporal dependence, the 2024 training baseline, seasonal behavior, and the absence of seasonal normalization limit interpretation. The diagnostic analysis does not modify the API, model, or thresholds.",
            "",
            f"Source result file: `{results['artifacts']['results_json']}`",
            f"Source model file: `{results['artifacts']['model']}`",
            "",
        ]
    )
    return "\n".join(lines)


def run_diagnostics(
    dataset_path: str | Path = DEFAULT_DATASET,
    artifact_dir: str | Path = DEFAULT_ARTIFACT_DIR,
) -> dict[str, Any]:
    root = Path(artifact_dir)
    results_path = root / "rainfall_anomaly_results.json"
    model_path = root / "rainfall_isolation_forest.joblib"
    for required_path in (results_path, model_path):
        if not required_path.is_file():
            raise FileNotFoundError(f"Required saved experiment artifact not found: {required_path}")
    try:
        results = json.loads(results_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Unable to read saved experiment results {results_path}: {error}") from error
    bundle = load_model_bundle(model_path)

    frame, _ = load_and_validate_dataset(dataset_path)
    splits = chronological_splits(add_rainfall_features(frame))
    train = splits["train"].copy()
    test = splits["test"].copy()
    if bundle["split_dates"]["test"]["start"] != results["splits"]["test"]["start"]:
        raise ValueError("Saved model and results disagree on the test split start date")
    if bundle["split_dates"]["test"]["end"] != results["splits"]["test"]["end"]:
        raise ValueError("Saved model and results disagree on the test split end date")
    if not np.isclose(bundle["score_threshold"], results["model"]["score_threshold"]):
        raise ValueError("Saved model and results disagree on the anomaly threshold")

    scores = bundle["pipeline"].score_samples(test.loc[:, FEATURE_COLUMNS].to_numpy(dtype=float))
    if_flags = scores < float(bundle["score_threshold"])
    baseline_threshold = test["grid_cell_id"].map(bundle["baseline_thresholds_mm"])
    if baseline_threshold.isna().any():
        raise ValueError("Saved model does not have baseline thresholds for every test cell")
    baseline_flags = test["rainfall_7d_mm"].to_numpy() <= baseline_threshold.to_numpy()
    test["anomaly_score"] = scores
    test["if_flag"] = if_flags
    test["baseline_flag"] = baseline_flags
    test["baseline_threshold_mm"] = baseline_threshold.to_numpy()
    test["flag_class"] = np.select(
        [baseline_flags & ~if_flags, ~baseline_flags & if_flags, baseline_flags & if_flags],
        ["baseline_only", "if_only", "both"],
        default="neither",
    )
    counts = {
        group: int(test["flag_class"].eq(group).sum())
        for group in ("baseline_only", "if_only", "both", "neither")
    }
    saved_test = results["evaluation"]["test"]
    if len(test) != saved_test["observations"]:
        raise ValueError("Recomputed test observations do not match saved results")
    if counts["both"] != saved_test["agreement"]["overlap"]:
        raise ValueError("Recomputed baseline/model overlap does not match saved results")
    if counts["if_only"] + counts["both"] != saved_test["isolation_forest"]["flagged"]:
        raise ValueError("Recomputed model flag count does not match saved results")
    if counts["baseline_only"] + counts["both"] != saved_test["baseline"]["flagged"]:
        raise ValueError("Recomputed baseline flag count does not match saved results")

    score_distribution = {
        "count": int(len(scores)),
        "min": float(np.min(scores)),
        "p01": float(np.quantile(scores, 0.01)),
        "p05": float(np.quantile(scores, 0.05)),
        "median": float(np.median(scores)),
        "p95": float(np.quantile(scores, 0.95)),
        "p99": float(np.quantile(scores, 0.99)),
        "max": float(np.max(scores)),
        "mean": float(np.mean(scores)),
        "std": float(np.std(scores)),
    }
    for key, value in score_distribution.items():
        saved_value = saved_test["isolation_forest"]["anomaly_score_distribution"][key]
        if not np.isclose(value, saved_value, rtol=1e-9, atol=1e-12):
            raise ValueError(f"Recomputed score distribution does not match saved result: {key}")

    threshold_values = np.asarray(list(bundle["baseline_thresholds_mm"].values()), dtype=float)
    train_zero = int(train["rainfall_7d_mm"].eq(0).sum())
    test_zero = int(test["rainfall_7d_mm"].eq(0).sum())
    training_baseline_flags = train["rainfall_7d_mm"].to_numpy() <= train["grid_cell_id"].map(
        bundle["baseline_thresholds_mm"]
    ).to_numpy()
    if_flags_feature_summary, feature_shifts = _feature_summary(test)
    representatives = _representatives(test)

    monthly = {}
    for label, subset in (("train", train), ("test", test)):
        if label == "train":
            subset_scores = bundle["pipeline"].score_samples(subset.loc[:, FEATURE_COLUMNS].to_numpy(dtype=float))
            subset_if_flags = subset_scores < float(bundle["score_threshold"])
        else:
            subset_if_flags = if_flags
        subset_baseline = subset["rainfall_7d_mm"].to_numpy() <= subset["grid_cell_id"].map(
            bundle["baseline_thresholds_mm"]
        ).to_numpy()
        monthly[label + "_if"] = {
            "rates": [],
            "counts": [],
        }
        monthly[label + "_baseline"] = {
            "rates": [],
            "counts": [],
        }
        month_values = subset["observation_date"].dt.month
        for month in range(7, 13):
            selection = month_values.eq(month).to_numpy()
            month_count = int(selection.sum())
            monthly[label + "_if"]["counts"].append(month_count)
            monthly[label + "_if"]["rates"].append(
                float(subset_if_flags[selection].mean()) if month_count else 0.0
            )
            monthly[label + "_baseline"]["counts"].append(month_count)
            monthly[label + "_baseline"]["rates"].append(
                float(subset_baseline[selection].mean()) if month_count else 0.0
            )

    diagnostic: dict[str, Any] = {
        "source_dataset": str(Path(dataset_path).resolve()),
        "source_results": str(results_path.resolve()),
        "source_model": str(model_path.resolve()),
        "scoring_action": "loaded saved pipeline and called score_samples; no model fitting",
        "test": {
            "observations": int(len(test)),
            "score_threshold": float(bundle["score_threshold"]),
            "if_flagged": int(if_flags.sum()),
            "if_flag_rate": float(if_flags.mean()),
            "baseline_flagged": int(baseline_flags.sum()),
            "baseline_flag_rate": float(baseline_flags.mean()),
            "baseline_only": counts["baseline_only"],
            "if_only": counts["if_only"],
            "both": counts["both"],
            "neither": counts["neither"],
            "score_distribution": score_distribution,
            "zero_7d_count": test_zero,
            "zero_7d_rate": float(test_zero / len(test)),
        },
        "training_baseline": {
            "observations": int(len(train)),
            "baseline_flagged": int(training_baseline_flags.sum()),
            "baseline_flag_rate": float(training_baseline_flags.mean()),
            "zero_7d_count": train_zero,
            "zero_7d_rate": float(train_zero / len(train)),
        },
        "baseline_thresholds_mm": {
            "min": float(threshold_values.min()),
            "median": float(np.median(threshold_values)),
            "max": float(threshold_values.max()),
            "zero_cells": int((threshold_values == 0).sum()),
            "cells": int(len(threshold_values)),
        },
        "if_flagged_feature_comparison": if_flags_feature_summary,
        "median_shifts_in_test_iqrs": feature_shifts,
        "monthly_rates": monthly,
    }

    output_dir = root / "diagnostics"
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "rainfall_anomaly_diagnostics.json").write_text(
        json.dumps(diagnostic, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    representatives.to_csv(output_dir / "representative_test_observations.csv", index=False)
    _flag_groups_plot(counts, output_dir / "flag_groups.svg")
    _score_histogram_plot(test, float(bundle["score_threshold"]), output_dir / "score_distribution.svg")
    _feature_shift_plot(feature_shifts, output_dir / "feature_medians.svg")
    _monthly_plot(monthly, output_dir / "monthly_flag_rates.svg")
    (output_dir / "diagnostic_report.md").write_text(
        _markdown_report(results, diagnostic, representatives), encoding="utf-8"
    )
    diagnostic["output_directory"] = str(output_dir.resolve())
    return diagnostic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--artifact-dir", type=Path, default=DEFAULT_ARTIFACT_DIR)
    args = parser.parse_args()
    diagnostic = run_diagnostics(args.dataset, args.artifact_dir)
    print(json.dumps(diagnostic, indent=2))
    print(f"Report: {Path(diagnostic['output_directory']) / 'diagnostic_report.md'}")


if __name__ == "__main__":
    main()
