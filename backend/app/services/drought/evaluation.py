"""Evaluation contract for a future labeled drought classifier."""
from __future__ import annotations


def evaluation_requirements() -> dict[str, str]:
    return {"split": "temporal or grouped, with an untouched test set", "metrics": "precision, recall, F1, balanced accuracy, confusion matrix", "status": "pending verified reference labels"}
