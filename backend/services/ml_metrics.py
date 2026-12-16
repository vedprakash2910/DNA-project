"""Train/test split and evaluation metrics, written in plain Python on purpose.

No scikit-learn needed here, so the numbers are easy to read, test by hand and
explain. Vocabulary:

train/test split   : data the model learns from vs. data held back to judge it.
accuracy           : correct predictions / all predictions.
precision          : of everything predicted as class X, how much really was X.
recall             : of everything that really is X, how much we found.
F1                 : harmonic mean of precision and recall (punishes a big gap).
confusion matrix   : table, rows = actual class, columns = predicted class.
binary / multiclass: 2 labels vs. 3 or more labels.
class imbalance    : one label is much rarer than another; accuracy then misleads.
"""

import random
from collections import Counter

IMBALANCE_WARNING_RATIO = 3.0  # majority class > 3x the minority class


# --------------------------------------------------------------------------
# Class distribution / imbalance
# --------------------------------------------------------------------------
def class_distribution(labels):
    """Return {label: count} in a stable (sorted) order."""
    counts = Counter(labels)
    return {label: counts[label] for label in sorted(counts)}


def imbalance_ratio(distribution):
    """Largest class count / smallest class count (1.0 = perfectly balanced)."""
    counts = list(distribution.values())
    if not counts or min(counts) == 0:
        return float("inf")
    return round(max(counts) / min(counts), 2)


def majority_baseline_accuracy(labels):
    """Accuracy of a 'model' that always predicts the most common label.

    A real model must beat this. With imbalanced data it is often already high.
    """
    if not labels:
        return 0.0
    return round(max(Counter(labels).values()) / len(labels), 4)


# --------------------------------------------------------------------------
# Train / test split
# --------------------------------------------------------------------------
def stratified_train_test_split(labels, test_size=0.25, seed=42):
    """Return (train_indices, test_indices).

    Stratified = every class keeps (about) the same share in train and test, so a
    rare class cannot vanish from the test set. Needs >= 2 rows per class (one to
    train on, one to test on). The seed makes the split repeatable.
    """
    if not 0 < test_size < 1:
        raise ValueError("test_size must be between 0 and 1 (exclusive)")

    by_label = {}
    for index, label in enumerate(labels):
        by_label.setdefault(label, []).append(index)

    rng = random.Random(seed)
    train, test = [], []
    for label in sorted(by_label):
        indices = by_label[label][:]
        if len(indices) < 2:
            raise ValueError(f"Class '{label}' has only {len(indices)} example; need at least 2")
        rng.shuffle(indices)
        n_test = min(max(1, round(len(indices) * test_size)), len(indices) - 1)
        test.extend(indices[:n_test])
        train.extend(indices[n_test:])

    train.sort()
    test.sort()
    return train, test


# --------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------
def confusion_matrix(y_true, y_pred, labels):
    """matrix[i][j] = how many rows of actual class labels[i] were predicted labels[j]."""
    position = {label: i for i, label in enumerate(labels)}
    matrix = [[0] * len(labels) for _ in labels]
    for actual, predicted in zip(y_true, y_pred):
        if actual in position and predicted in position:
            matrix[position[actual]][position[predicted]] += 1
    return matrix


def _safe_divide(numerator, denominator):
    return numerator / denominator if denominator else 0.0


def _class_scores(matrix, index):
    """precision / recall / F1 / support for the class at `index` (one-vs-rest)."""
    true_positive = matrix[index][index]
    false_positive = sum(row[index] for row in matrix) - true_positive
    false_negative = sum(matrix[index]) - true_positive

    precision = _safe_divide(true_positive, true_positive + false_positive)
    recall = _safe_divide(true_positive, true_positive + false_negative)
    f1 = _safe_divide(2 * precision * recall, precision + recall)
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "support": sum(matrix[index]),
    }


def evaluate(y_true, y_pred, labels, positive_label=None):
    """All metrics in one dict.

    binary     (2 labels): precision/recall/F1 are for `positive_label`
                           (default: the rarer class in y_true).
    multiclass (3+ labels): precision/recall/F1 are the MACRO average, i.e. the
                           plain mean over classes, so a rare class counts as much
                           as a common one. Per-class numbers are always included.
    """
    labels = list(labels)
    matrix = confusion_matrix(y_true, y_pred, labels)
    total = len(y_true)
    correct = sum(matrix[i][i] for i in range(len(labels)))
    per_class = {label: _class_scores(matrix, i) for i, label in enumerate(labels)}

    if len(labels) == 2:
        if positive_label is None:
            counts = Counter(y_true)
            positive_label = min(labels, key=lambda label: (counts[label], label))
        if positive_label not in per_class:
            raise ValueError(f"positive_label '{positive_label}' is not one of {labels}")
        chosen = per_class[positive_label]
        task, average = "binary", f"binary (positive class: {positive_label})"
        precision, recall, f1 = chosen["precision"], chosen["recall"], chosen["f1"]
    else:
        task, average = "multiclass", "macro"
        scores = list(per_class.values())
        precision = sum(s["precision"] for s in scores) / len(scores)
        recall = sum(s["recall"] for s in scores) / len(scores)
        f1 = sum(s["f1"] for s in scores) / len(scores)
        positive_label = None

    return {
        "task": task,
        "average": average,
        "positive_label": positive_label,
        "samples": total,
        "accuracy": round(_safe_divide(correct, total), 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "per_class": per_class,
        "confusion_matrix": {"labels": labels, "matrix": matrix},
    }
