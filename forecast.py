"""Train on earlier windows, evaluate on later windows. No future features."""

import csv
import json
import random
from pathlib import Path
from statistics import mean, pstdev

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)


def synthetic():
    rng = random.Random(83)
    for _ in range(1800):
        base = rng.uniform(0.01, 0.65)
        drift = rng.choice([0, 0, 0, 0.02, 0.04, 0.08, -0.03])
        path = [max(0.002, base + i * drift + rng.gauss(0, 0.065)) for i in range(11)]
        if rng.random() < 0.08:
            path[rng.randrange(7)] += 0.75
        if rng.random() < 0.035:
            path[9] = 3
        yield path[:8], int(max(path[8:]) >= 1)


def features(seq):
    return [
        seq[-1],
        mean(seq),
        max(seq),
        pstdev(seq),
        mean(seq[-3:]) - mean(seq[:3]),
        sum(v >= 1 for v in seq),
    ]


def scores(actual, predicted):
    result = {
        k: round(float(fn(actual, predicted, zero_division=0)), 4)
        for k, fn in [
            ("precision", precision_score),
            ("recall", recall_score),
            ("f1", f1_score),
        ]
    }
    result.update(
        accuracy=round(float(accuracy_score(actual, predicted)), 4),
        matrix=confusion_matrix(actual, predicted, labels=[0, 1]).tolist(),
        n=len(actual),
    )
    return result


class Forecast:
    def __init__(self, path=None):
        if path and path.exists():
            with path.open(encoding="utf-8-sig", newline="") as f:
                rows = [
                    ([float(r["x" + str(i)]) for i in range(8)], int(r["failure"]))
                    for r in csv.DictReader(f)
                ]
            if len(rows) < 100 or any(
                any(not 0 <= v <= 10 for v in seq) for seq, y in rows
            ):
                raise ValueError("Use at least 100 rows with ratios between 0 and 10")
            source = "Custom CSV"
        else:
            rows = list(synthetic())
            source = "Synthetic"
        split = int(len(rows) * 0.8)
        end = split - 10 if source == "Custom CSV" else split
        X = [features(x) for x, y in rows]
        y = [y for x, y in rows]
        if set(y[:end]) != {0, 1} or set(y[split:]) != {0, 1}:
            raise ValueError(
                "Both parts of the dataset must contain both 0 and 1 labels"
            )
        self.model = RandomForestClassifier(
            n_estimators=64, min_samples_leaf=6, random_state=31
        ).fit(X[:end], y[:end])
        self.stats = dict(
            source=source, train=end, **scores(y[split:], self.model.predict(X[split:]))
        )

    def predict(self, seq):
        if len(seq) < 8:
            return None
        return round(float(self.model.predict_proba([features(seq[-8:])])[0, 1]), 3)


def windows(rows):
    """Only score uninterrupted series from one service and run."""
    for i in range(7, len(rows) - 3):
        chunk = rows[i - 7 : i + 4]
        if len({r["run"] for r in chunk}) == 1 and rows[i]["risk"] is not None:
            yield (
                [x["ratio"] for x in chunk[:8]],
                int(max(x["ratio"] for x in chunk[8:]) >= 1),
                rows[i]["risk"],
            )


if __name__ == "__main__":
    print(json.dumps(Forecast(Path("data/training.csv")).stats, indent=2))
