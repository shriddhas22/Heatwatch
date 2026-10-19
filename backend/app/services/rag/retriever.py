"""Deterministic local TF-IDF retrieval with explicit source metadata."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer


@dataclass
class Document:
    text: str
    source_url: str
    title: str


class LocalRetriever:
    def __init__(self, documents: list[Document] | None = None) -> None:
        self.documents = documents or []
        self.vectorizer = TfidfVectorizer(stop_words="english") if self.documents else None
        self.matrix = self.vectorizer.fit_transform([item.text for item in self.documents]) if self.vectorizer else None

    def search(self, query: str, limit: int = 3) -> list[dict[str, str]]:
        if not self.documents or not self.vectorizer or self.matrix is None:
            return []
        scores = (self.vectorizer.transform([query]) @ self.matrix.T).toarray()[0]
        indexes = scores.argsort()[::-1]
        return [{"title": self.documents[index].title, "source_url": self.documents[index].source_url, "text": self.documents[index].text, "score": f"{scores[index]:.4f}"} for index in indexes[:limit] if scores[index] > 0]
