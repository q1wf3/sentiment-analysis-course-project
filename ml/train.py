"""Train and evaluate a three-class classifier on separate review and tweet splits."""

import csv
import json
import platform
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline

from app.text import normalize_text
from ml.download import RAW, SOURCES, verified

SEED = 42
LABELS = ["negative", "neutral", "positive"]
MODEL_VERSION = "1.0.0"
REVIEW = "RuReviews"
TWEET = "RuSentiTweet"


@dataclass(frozen=True)
class Example:
    text: str
    label: str
    domain: str


def read_examples(name: str, domain: str) -> list[Example]:
    delimiter = "\t" if domain == REVIEW else ","
    text_column = "review" if domain == REVIEW else "text"
    label_column = "sentiment" if domain == REVIEW else "label"
    examples = []
    with (RAW / name).open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream, delimiter=delimiter):
            label = row[label_column].strip()
            if domain == REVIEW and label == "neautral":
                label = "neutral"  # Spelling in the original RuReviews file.
            text = normalize_text(row[text_column])
            if label in LABELS and text:
                examples.append(Example(text, label, domain))
    return examples


def clean_sources(*groups: list[Example]) -> list[list[Example]]:
    labels_by_text = defaultdict(set)
    for group in groups:
        for record in group:
            labels_by_text[record.text].add(record.label)
    seen = set()
    clean_groups = []
    # The author test goes first, so its texts cannot reappear in training.
    for group in groups:
        clean = []
        for record in group:
            if len(labels_by_text[record.text]) == 1 and record.text not in seen:
                clean.append(record)
                seen.add(record.text)
        clean_groups.append(clean)
    return clean_groups


def stratified(records: list[Example], test_size: float):
    return train_test_split(
        records,
        test_size=test_size,
        random_state=SEED,
        stratify=[record.label for record in records],
    )


def describe(y_true, y_pred):
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "macro_f1": f1_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0),
        "report": classification_report(
            y_true, y_pred, labels=LABELS, output_dict=True, zero_division=0
        ),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=LABELS).tolist(),
    }


def by_domain(records: list[Example], predictions):
    scores = {}
    predictions = np.asarray(predictions)
    for domain in ("combined", REVIEW, TWEET):
        mask = np.array([domain == "combined" or item.domain == domain for item in records])
        labels = [record.label for record, keep in zip(records, mask, strict=True) if keep]
        scores[domain] = describe(labels, predictions[mask])
    return scores


def counts(records: list[Example]):
    return {
        domain: dict(sorted(Counter(item.label for item in records if item.domain == domain).items()))
        for domain in (REVIEW, TWEET)
    }


def main():
    fingerprints = {
        name: sha256(verified(RAW / name, signature)).hexdigest()
        for name, (_, signature) in SOURCES.items()
    }
    social_test, social_pool, review_pool = clean_sources(
        read_examples("rusentitweet_test.csv", TWEET),
        read_examples("rusentitweet_train.csv", TWEET),
        read_examples("rureviews.csv", REVIEW),
    )
    review_train, review_holdout = stratified(review_pool, 0.30)
    review_validation, review_test = stratified(review_holdout, 0.50)
    social_train, social_validation = stratified(social_pool, 0.18)
    train = review_train + social_train
    validation = review_validation + social_validation
    test = review_test + social_test

    features = FeatureUnion(
        [
            (
                "word",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    min_df=2,
                    max_features=80_000,
                    sublinear_tf=True,
                    token_pattern=r"(?u)\b\w+\b",
                ),
            ),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char", ngram_range=(2, 5), min_df=3, max_features=90_000, sublinear_tf=True
                ),
            ),
        ]
    )
    train_x = features.fit_transform([row.text for row in train])
    validation_x = features.transform([row.text for row in validation])
    train_y = [row.label for row in train]
    cells = Counter((row.domain, row.label) for row in train)
    # Both domains and each of the three classes contribute the same total fit weight.
    weights = [len(train) / (len(cells) * cells[row.domain, row.label]) for row in train]
    candidates = {
        "most_frequent": DummyClassifier(strategy="most_frequent"),
        "multinomial_nb": MultinomialNB(alpha=0.5),
        "logistic_c1": LogisticRegression(C=1, max_iter=500, random_state=SEED),
        "logistic_c4": LogisticRegression(C=4, max_iter=500, random_state=SEED),
    }
    validation_scores = {}
    for name, estimator in candidates.items():
        options = {} if name == "most_frequent" else {"sample_weight": weights}
        estimator.fit(train_x, train_y, **options)
        validation_scores[name] = by_domain(validation, estimator.predict(validation_x))
        print(name, {k: round(v["macro_f1"], 4) for k, v in validation_scores[name].items()}, flush=True)
    winner = max(
        candidates,
        key=lambda name: np.mean(
            [validation_scores[name][domain]["macro_f1"] for domain in (REVIEW, TWEET)]
        ),
    )
    model = Pipeline([("features", features), ("classifier", candidates[winner])])
    test_x = features.transform([row.text for row in test])
    report = {
        "model_version": MODEL_VERSION,
        "winner": winner,
        "seed": SEED,
        "versions": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
            "joblib": joblib.__version__,
        },
        "sha256": fingerprints,
        "labels": LABELS,
        "splits": {"train": counts(train), "validation": counts(validation), "test": counts(test)},
        "feature_counts": {
            name: len(vectorizer.vocabulary_) for name, vectorizer in features.transformer_list
        },
        "validation": validation_scores,
        "test": by_domain(test, candidates[winner].predict(test_x)),
        "test_baseline": by_domain(test, candidates["most_frequent"].predict(test_x)),
    }
    Path("models").mkdir(exist_ok=True)
    temporary = Path("models/sentiment.tmp")
    joblib.dump({"version": MODEL_VERSION, "pipeline": model}, temporary, compress=3)
    temporary.replace("models/sentiment.joblib")
    Path("models/metrics.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(winner, {k: round(v["macro_f1"], 4) for k, v in report["test"].items()}, flush=True)


if __name__ == "__main__":
    main()
