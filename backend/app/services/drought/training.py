"""Training entry point placeholder for verified drought-reference labels."""
from __future__ import annotations

import pandas as pd


def train_classifier(frame: pd.DataFrame) -> None:
    if "drought_label" not in frame.columns:
        raise ValueError("Training requires verified drought_label values; none are fabricated")
    raise NotImplementedError("Classifier training remains pending reference-label validation")
