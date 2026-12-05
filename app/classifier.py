"""Load the project model and score a group of texts."""

from pathlib import Path
from typing import Protocol

import joblib

from app.schemas import Label, Prediction
from app.text import normalize_text


class Predictor(Protocol):
    version: str

    def predict(self, texts: list[str]) -> list[Prediction]: ...


class SentimentClassifier:
    def __init__(self, path: Path):
        artifact = joblib.load(path)
        self.version = artifact["version"]
        self.pipeline = artifact["pipeline"]

    def predict(self, texts: list[str]) -> list[Prediction]:
        probabilities = self.pipeline.predict_proba([normalize_text(text) for text in texts])
        classes = self.pipeline.classes_.tolist()
        results = []
        for position, (text, scores) in enumerate(zip(texts, probabilities, strict=True), 1):
            values: dict[Label, float] = dict(zip(classes, map(float, scores), strict=True))
            label = max(classes, key=values.__getitem__)
            results.append(Prediction(position=position, text=text, label=label, scores=values))
        return results
