"""OPTIONAL machine-learning classifier. Rule-based classification always comes first.

Use this only when you have LABELLED data (pairs a person has already tagged, for
example "benign" / "harmful") that the fixed rules in classification_service.py
cannot express. Without labels there is nothing to learn from, and predictions
fall back to the rules.

Workflow in train():
    validate -> remove duplicate pairs -> extract features -> split (stratified)
    -> fit on TRAIN only -> evaluate on TEST -> compare with baselines -> warn.

scikit-learn is an optional dependency (requirements-ml.txt). The rest of the
backend works without it.
"""

import logging
import threading

from services import ml_metrics
from services.classification_service import RULE_LABELS
from services.ml_features import (
    FEATURE_NAMES,
    RULE_LEAKING_FEATURES,
    extract_features,
    to_vector,
)
from utils.exceptions import DNAAppError, InvalidTrainingDataError, MLNotAvailableError
from utils.validation import validate_sequence_pair

logger = logging.getLogger(__name__)

MODEL_NAMES = ("logistic_regression", "decision_tree")
MIN_EXAMPLES = 6
MAX_EXAMPLES = 2000
MAX_LABEL_LENGTH = 50
MAX_STORED_MODELS = 100          # one per user, oldest evicted first
SUSPICIOUSLY_PERFECT = 1.0       # test score this high on a small test set is a red flag
SMALL_TEST_SET = 30

# Trained models live in memory only: they are lost when the server restarts.
_models = {}
_lock = threading.Lock()


# --------------------------------------------------------------------------
# Optional dependency
# --------------------------------------------------------------------------
def sklearn_available():
    try:
        import sklearn  # noqa: F401
    except ImportError:
        return False
    return True


def _require_sklearn():
    if not sklearn_available():
        raise MLNotAvailableError(
            "The ML classifier needs scikit-learn. Run: pip install scikit-learn "
            "(rule-based classification works without it)."
        )


def _build_model(model_name, seed, balance_classes):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeClassifier

    class_weight = "balanced" if balance_classes else None
    if model_name == "logistic_regression":
        # The scaler lives INSIDE the pipeline so it is fitted on train data only.
        return make_pipeline(
            StandardScaler(),
            LogisticRegression(max_iter=1000, class_weight=class_weight, random_state=seed),
        )
    return DecisionTreeClassifier(max_depth=4, class_weight=class_weight, random_state=seed)


def _feature_weights(model, model_name, feature_names):
    """How much each feature mattered (importance for trees, mean |coef| for logistic)."""
    if model_name == "decision_tree":
        values = model.feature_importances_
    else:
        coefficients = model.steps[-1][1].coef_
        values = abs(coefficients).mean(axis=0)
    weights = {name: round(float(v), 4) for name, v in zip(feature_names, values)}
    return dict(sorted(weights.items(), key=lambda item: -item[1]))


# --------------------------------------------------------------------------
# Input preparation
# --------------------------------------------------------------------------
def _prepare_examples(examples):
    """Validate sequences/labels and drop exact duplicates.

    Returns (rows, removed_duplicates). Each row: dict(reference, sample, label).
    Same pair with two different labels is contradictory -> error.
    """
    if len(examples) < MIN_EXAMPLES:
        raise InvalidTrainingDataError(
            f"Need at least {MIN_EXAMPLES} labelled examples to train (got {len(examples)}). "
            "Without enough labelled data use the rule-based classifier instead."
        )
    if len(examples) > MAX_EXAMPLES:
        raise InvalidTrainingDataError(
            f"Too many examples ({len(examples)}). Maximum is {MAX_EXAMPLES}."
        )

    seen = {}
    rows = []
    duplicates = 0
    for number, example in enumerate(examples, start=1):
        label = str(example["label"]).strip()
        if not label or len(label) > MAX_LABEL_LENGTH:
            raise InvalidTrainingDataError(
                f"Example #{number}: label must be 1-{MAX_LABEL_LENGTH} characters"
            )
        try:
            reference, sample = validate_sequence_pair(example["reference"], example["sample"])
        except DNAAppError as error:
            raise InvalidTrainingDataError(f"Example #{number}: {error.message}") from error

        key = (reference, sample)
        if key in seen:
            if seen[key] != label:
                raise InvalidTrainingDataError(
                    f"Example #{number} repeats an earlier reference/sample pair with a "
                    f"different label ('{seen[key]}' vs '{label}'). Fix the contradiction."
                )
            duplicates += 1
            continue
        seen[key] = label
        rows.append({"reference": reference, "sample": sample, "label": label})

    return rows, duplicates


def _warning(code, message):
    return {"code": code, "message": message}


# --------------------------------------------------------------------------
# Training
# --------------------------------------------------------------------------
def train(
    user_id,
    examples,
    model_name="decision_tree",
    test_size=0.25,
    seed=42,
    positive_label=None,
    balance_classes=True,
    exclude_features=None,
):
    """Train on labelled examples, evaluate on a held-out test set, store the model."""
    _require_sklearn()
    if model_name not in MODEL_NAMES:
        raise InvalidTrainingDataError(f"model must be one of {list(MODEL_NAMES)}")

    exclude_features = list(dict.fromkeys(exclude_features or []))
    unknown = [name for name in exclude_features if name not in FEATURE_NAMES]
    if unknown:
        raise InvalidTrainingDataError(f"Unknown feature(s) to exclude: {unknown}")
    feature_names = [name for name in FEATURE_NAMES if name not in exclude_features]
    if not feature_names:
        raise InvalidTrainingDataError("At least one feature must remain.")

    rows, duplicates = _prepare_examples(examples)
    labels = [row["label"] for row in rows]
    distribution = ml_metrics.class_distribution(labels)
    class_names = list(distribution)

    if len(class_names) < 2:
        raise InvalidTrainingDataError(
            "Training data has only one label; a classifier needs at least two."
        )
    too_small = [name for name, count in distribution.items() if count < 2]
    if too_small:
        raise InvalidTrainingDataError(
            f"Each label needs at least 2 examples (one to train, one to test). "
            f"Too few for: {too_small}"
        )
    if positive_label is not None and len(class_names) == 2 and positive_label not in class_names:
        raise InvalidTrainingDataError(
            f"positive_label '{positive_label}' is not one of {class_names}"
        )

    warnings = []
    if duplicates:
        warnings.append(_warning(
            "duplicates_removed",
            f"{duplicates} duplicate example(s) were removed so the same pair cannot "
            "appear in both the train and test sets (data leakage).",
        ))

    # ---- features -------------------------------------------------------
    all_features, rule_labels = [], []
    for row in rows:
        features, summary = extract_features(row["reference"], row["sample"])
        all_features.append(features)
        rule_labels.append(summary["overall_classification"])
    vectors = [to_vector(f, feature_names) for f in all_features]

    # ---- split ----------------------------------------------------------
    try:
        train_idx, test_idx = ml_metrics.stratified_train_test_split(labels, test_size, seed)
    except ValueError as error:
        raise InvalidTrainingDataError(str(error)) from error

    x_train = [vectors[i] for i in train_idx]
    y_train = [labels[i] for i in train_idx]
    x_test = [vectors[i] for i in test_idx]
    y_test = [labels[i] for i in test_idx]

    # ---- class imbalance ------------------------------------------------
    ratio = ml_metrics.imbalance_ratio(distribution)
    baseline_accuracy = ml_metrics.majority_baseline_accuracy(y_test)
    if ratio > ml_metrics.IMBALANCE_WARNING_RATIO:
        warnings.append(_warning(
            "class_imbalance",
            f"Classes are imbalanced (largest/smallest = {ratio}). Accuracy can look good "
            f"while the rare class is missed: an always-'{max(distribution, key=distribution.get)}' "
            f"model already scores {baseline_accuracy:.0%}. Judge the model by recall and F1 "
            f"and the confusion matrix. "
            + ("class_weight='balanced' is ON." if balance_classes
               else "Consider balance_classes=true.")
        ))

    # ---- leakage checks -------------------------------------------------
    train_set = {tuple(v) for v in x_train}
    overlap = sum(tuple(v) in train_set for v in x_test)
    if overlap:
        warnings.append(_warning(
            "feature_overlap",
            f"{overlap} of {len(x_test)} test rows have exactly the same feature values as a "
            "training row. The test score may be optimistic because the model has effectively "
            "seen these cases.",
        ))

    agreement = sum(a == b for a, b in zip(labels, rule_labels)) / len(labels)
    labels_match_rules = set(class_names) <= set(RULE_LABELS)
    leaking = [name for name in RULE_LEAKING_FEATURES if name in feature_names]
    if labels_match_rules and agreement >= 0.9:
        message = (
            f"{agreement:.0%} of your labels equal the rule-based severity labels, so the "
            "model mostly re-learns the rules (label leakage) and a high score proves "
            "nothing new. Prefer labels from an independent source."
        )
        if leaking:
            message += (
                f" The features {leaking} determine those labels; "
                f"exclude_features={list(RULE_LEAKING_FEATURES)} removes the direct leak."
            )
        warnings.append(_warning("label_leakage", message))

    # ---- fit on TRAIN only, evaluate on TEST -----------------------------
    model = _build_model(model_name, seed, balance_classes)
    model.fit(x_train, y_train)

    test_metrics = ml_metrics.evaluate(y_test, list(model.predict(x_test)), class_names, positive_label)
    train_metrics = ml_metrics.evaluate(y_train, list(model.predict(x_train)), class_names, positive_label)

    if test_metrics["accuracy"] >= SUSPICIOUSLY_PERFECT and len(y_test) < SMALL_TEST_SET:
        warnings.append(_warning(
            "perfect_score_small_test",
            f"100% accuracy on only {len(y_test)} test rows is not strong evidence. "
            "Collect more labelled data before trusting the model.",
        ))
    if train_metrics["accuracy"] - test_metrics["accuracy"] > 0.2:
        warnings.append(_warning(
            "overfitting",
            "Training accuracy is much higher than test accuracy: the model memorised the "
            "training data. Try a simpler model or more data.",
        ))
    if test_metrics["accuracy"] <= baseline_accuracy:
        warnings.append(_warning(
            "no_better_than_baseline",
            "Test accuracy does not beat always predicting the most common label. "
            "The rule-based classifier is the better choice for now.",
        ))

    # ---- compare with the rules on the SAME test rows -------------------
    rule_baseline = None
    if labels_match_rules:
        rule_pred = [rule_labels[i] for i in test_idx]
        rule_baseline = ml_metrics.evaluate(y_test, rule_pred, class_names, positive_label)

    with _lock:
        _models.pop(user_id, None)
        _models[user_id] = {
            "model": model,
            "model_name": model_name,
            "feature_names": feature_names,
            "classes": class_names,
            "test_metrics": test_metrics,
        }
        while len(_models) > MAX_STORED_MODELS:
            _models.pop(next(iter(_models)))

    logger.info(
        "ML model trained user=%s model=%s examples=%d test_accuracy=%.3f",
        user_id, model_name, len(rows), test_metrics["accuracy"],
    )

    return {
        "success": True,
        "message": "Model trained. Rule-based classification is still used alongside it.",
        "model": model_name,
        "task": test_metrics["task"],
        "features": feature_names,
        "feature_weights": _feature_weights(model, model_name, feature_names),
        "data": {
            "examples_used": len(rows),
            "duplicates_removed": duplicates,
            "train_size": len(train_idx),
            "test_size": len(test_idx),
            "class_distribution": distribution,
            "imbalance_ratio": ratio,
            "majority_baseline_accuracy": baseline_accuracy,
            "balance_classes": balance_classes,
            "seed": seed,
        },
        "train_metrics": train_metrics,
        "test_metrics": test_metrics,
        "rule_based_baseline": rule_baseline,
        "warnings": warnings,
    }


# --------------------------------------------------------------------------
# Prediction (rule-based first, ML second)
# --------------------------------------------------------------------------
def has_model(user_id):
    with _lock:
        return user_id in _models


def clear_model(user_id):
    """Forget the user's trained model. Returns True if there was one."""
    with _lock:
        return _models.pop(user_id, None) is not None


def predict(user_id, reference, sample):
    """Rule-based result always; ML result too when this user trained a model."""
    reference, sample = validate_sequence_pair(reference, sample)
    features, summary = extract_features(reference, sample)

    result = {
        "success": True,
        "method": "rule-based",
        "rule_based": {
            "overall_classification": summary["overall_classification"],
            "total_mutations": summary["total_mutations"],
            "mutation_rate_percent": summary["mutation_rate_percent"],
            "by_type": summary["by_type"],
            "by_subtype": summary["by_subtype"],
        },
        "ml": None,
        "note": "No ML model trained yet (or none available): showing the rule-based result only.",
    }

    with _lock:
        stored = _models.get(user_id)
    if stored is None or not sklearn_available():
        return result

    vector = [to_vector(features, stored["feature_names"])]
    model = stored["model"]
    label = str(model.predict(vector)[0])
    probabilities = model.predict_proba(vector)[0]
    classes = [str(c) for c in model.classes_]

    result["method"] = "rule-based + ml"
    result["note"] = (
        "Rule-based result is authoritative; the ML result is an extra opinion learned "
        "from your labelled data."
    )
    result["ml"] = {
        "model": stored["model_name"],
        "label": label,
        "confidence": round(float(max(probabilities)), 4),
        "probabilities": {c: round(float(p), 4) for c, p in zip(classes, probabilities)},
        "agrees_with_rules": label == summary["overall_classification"],
        "trained_test_f1": stored["test_metrics"]["f1"],
    }
    return result
