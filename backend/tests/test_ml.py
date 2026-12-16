"""Tests for the rule-based vocabulary and the OPTIONAL ML classifier.

Metric tests use numbers worked out by hand so a reader can check them on paper.
"""
import random

import pytest

from services import ml_metrics, ml_service
from services.classification_service import RULE_LABELS, overall_classification
from services.ml_features import FEATURE_NAMES, extract_features, to_vector

needs_sklearn = pytest.mark.skipif(
    not ml_service.sklearn_available(), reason="scikit-learn not installed"
)


@pytest.fixture(autouse=True)
def _forget_models():
    ml_service._models.clear()
    yield
    ml_service._models.clear()


# ---------------------------------------------------------------- data helpers
def random_dna(rng, length):
    return "".join(rng.choice("ACGT") for _ in range(length))


def substitute(sequence, positions):
    out = list(sequence)
    for p in positions:
        out[p] = {"A": "C", "C": "A", "G": "T", "T": "G"}[out[p]]  # always a transversion
    return "".join(out)


def make_pair(rng, kind, length=60):
    ref = random_dna(rng, length)
    if kind == "snp_only":
        positions = rng.sample(range(5, length - 5, 6), rng.randint(1, 3))
        return ref, substitute(ref, positions)
    # "has_indel": delete two bases in the middle (a clear, unambiguous indel)
    cut = rng.randint(10, length - 12)
    return ref, ref[:cut] + ref[cut + 2:]


def binary_examples(n_snp=20, n_indel=20, seed=1):
    rng = random.Random(seed)
    rows = []
    for kind, n in (("snp_only", n_snp), ("has_indel", n_indel)):
        for _ in range(n):
            ref, sample = make_pair(rng, kind)
            rows.append({"reference": ref, "sample": sample, "label": kind})
    return rows


# ============================================================ features / rules
def test_rule_labels_cover_every_overall_classification():
    values = {overall_classification(0, 0.0), overall_classification(1, 0.5),
              overall_classification(1, 2.0), overall_classification(1, 9.0)}
    assert values == set(RULE_LABELS)


def test_extract_features_matches_hand_count():
    # ATGCATGC -> ATGTATGC : one C->T substitution = a transition, rate 1/8 = 12.5 %
    features, summary = extract_features("ATGCATGC", "ATGTATGC")
    assert list(features) == FEATURE_NAMES
    assert features["total_mutations"] == 1
    assert features["substitutions"] == 1 and features["transitions"] == 1
    assert features["transversions"] == 0 and features["ti_tv_ratio"] == 0.0
    assert features["mutation_rate_percent"] == 12.5
    assert features["length_difference"] == 0
    assert summary["overall_classification"] == "High"
    assert len(to_vector(features)) == len(FEATURE_NAMES)


def test_identical_sequences_give_all_zero_mutation_features():
    features, summary = extract_features("ATGC", "ATGC")
    assert features["total_mutations"] == 0 and features["indel_fraction"] == 0.0
    assert summary["overall_classification"] == "No mutation detected"


# ===================================================================== metrics
def test_binary_metrics_by_hand():
    # actual pos x3: 2 found (TP=2), 1 missed (FN=1); actual neg x7: 1 false alarm (FP=1), TN=6
    y_true = ["pos"] * 3 + ["neg"] * 7
    y_pred = ["pos", "pos", "neg"] + ["pos"] + ["neg"] * 6
    result = ml_metrics.evaluate(y_true, y_pred, ["neg", "pos"], positive_label="pos")
    assert result["task"] == "binary"
    assert result["accuracy"] == 0.8
    assert result["precision"] == pytest.approx(2 / 3, abs=1e-4)
    assert result["recall"] == pytest.approx(2 / 3, abs=1e-4)
    assert result["f1"] == pytest.approx(2 / 3, abs=1e-4)
    # rows = actual, columns = predicted, in label order [neg, pos]
    assert result["confusion_matrix"] == {"labels": ["neg", "pos"], "matrix": [[6, 1], [1, 2]]}


def test_binary_default_positive_class_is_the_rarer_one():
    result = ml_metrics.evaluate(["a"] * 8 + ["b"] * 2, ["a"] * 10, ["a", "b"])
    assert result["positive_label"] == "b"
    assert result["recall"] == 0.0 and result["precision"] == 0.0 and result["f1"] == 0.0
    assert result["accuracy"] == 0.8  # looks fine, yet the rare class is never found


def test_multiclass_macro_average_by_hand():
    labels = ["x", "y", "z"]
    y_true = ["x", "x", "y", "y", "z", "z"]
    y_pred = ["x", "y", "y", "y", "z", "x"]
    result = ml_metrics.evaluate(y_true, y_pred, labels)
    assert result["task"] == "multiclass" and result["average"] == "macro"
    assert result["accuracy"] == pytest.approx(4 / 6, abs=1e-4)
    # precision: x=1/2, y=2/3, z=1/1 ; recall: x=1/2, y=1, z=1/2
    assert result["per_class"]["x"]["precision"] == 0.5
    assert result["per_class"]["z"]["recall"] == 0.5
    assert result["precision"] == pytest.approx((0.5 + 2 / 3 + 1) / 3, abs=1e-3)
    assert result["recall"] == pytest.approx((0.5 + 1 + 0.5) / 3, abs=1e-3)


def test_zero_division_is_zero_not_a_crash():
    result = ml_metrics.evaluate(["a", "a"], ["a", "a"], ["a", "b"], positive_label="b")
    assert result["precision"] == 0.0 and result["recall"] == 0.0 and result["f1"] == 0.0


def test_bad_positive_label_rejected():
    with pytest.raises(ValueError):
        ml_metrics.evaluate(["a", "b"], ["a", "b"], ["a", "b"], positive_label="c")


def test_class_distribution_and_imbalance():
    dist = ml_metrics.class_distribution(["a"] * 9 + ["b"] * 3)
    assert dist == {"a": 9, "b": 3}
    assert ml_metrics.imbalance_ratio(dist) == 3.0
    assert ml_metrics.majority_baseline_accuracy(["a"] * 9 + ["b"]) == 0.9


# ================================================================ train / test split
def test_split_is_stratified_disjoint_and_repeatable():
    labels = ["a"] * 20 + ["b"] * 10
    train, test = ml_metrics.stratified_train_test_split(labels, test_size=0.2, seed=7)
    assert not set(train) & set(test)
    assert sorted(train + test) == list(range(30))
    assert [labels[i] for i in test].count("a") == 4   # 20 * 0.2
    assert [labels[i] for i in test].count("b") == 2   # 10 * 0.2
    assert (train, test) == ml_metrics.stratified_train_test_split(labels, 0.2, 7)
    assert test != ml_metrics.stratified_train_test_split(labels, 0.2, 8)[1]


def test_split_keeps_at_least_one_row_of_a_rare_class_on_each_side():
    train, test = ml_metrics.stratified_train_test_split(["a"] * 10 + ["b"] * 2, 0.25, 1)
    assert [i for i in train if i >= 10] and [i for i in test if i >= 10]


def test_split_rejects_single_example_class_and_bad_size():
    with pytest.raises(ValueError):
        ml_metrics.stratified_train_test_split(["a"] * 5 + ["b"], 0.25, 1)
    with pytest.raises(ValueError):
        ml_metrics.stratified_train_test_split(["a", "a", "b", "b"], 1.5, 1)


# ===================================================================== training
@needs_sklearn
@pytest.mark.parametrize("model", ["decision_tree", "logistic_regression"])
def test_binary_training_is_accurate_and_complete(model):
    result = ml_service.train("u1", binary_examples(), model_name=model, positive_label="has_indel")
    assert result["task"] == "binary"
    assert result["data"]["train_size"] + result["data"]["test_size"] == 40
    assert result["test_metrics"]["accuracy"] >= 0.9
    assert result["test_metrics"]["confusion_matrix"]["labels"] == ["has_indel", "snp_only"]
    assert set(result["feature_weights"]) == set(FEATURE_NAMES)
    assert ml_service.has_model("u1")


@needs_sklearn
def test_multiclass_training():
    rng = random.Random(3)
    rows = []
    for kind, n in (("snp_only", 12), ("has_indel", 12)):
        for _ in range(n):
            ref, sample = make_pair(rng, kind)
            rows.append({"reference": ref, "sample": sample, "label": kind})
    for _ in range(12):  # third class: sample is a clean copy with a tail cut off
        ref = random_dna(rng, 60)
        rows.append({"reference": ref, "sample": ref[:-6], "label": "truncated"})
    result = ml_service.train("u1", rows)
    assert result["task"] == "multiclass"
    assert result["test_metrics"]["average"] == "macro"
    assert len(result["test_metrics"]["confusion_matrix"]["matrix"]) == 3


@needs_sklearn
def test_class_imbalance_is_reported():
    result = ml_service.train("u1", binary_examples(n_snp=40, n_indel=6))
    codes = {w["code"] for w in result["warnings"]}
    assert "class_imbalance" in codes
    assert result["data"]["imbalance_ratio"] > 3
    assert result["data"]["balance_classes"] is True


@needs_sklearn
def test_label_leakage_detected_when_labels_are_the_rule_output():
    rng = random.Random(5)
    rows, per_label = [], {}
    # Keep generating until every rule label has >= 3 examples (bounded, deterministic).
    for attempt in range(400):
        ref = random_dna(rng, 200)
        sample = substitute(ref, rng.sample(range(0, 200, 7), attempt % 15))
        _, summary = extract_features(ref, sample)
        label = summary["overall_classification"]
        if per_label.get(label, 0) < 6:
            per_label[label] = per_label.get(label, 0) + 1
            rows.append({"reference": ref, "sample": sample, "label": label})
        if len(per_label) == len(RULE_LABELS) and min(per_label.values()) >= 3:
            break
    assert set(per_label) == set(RULE_LABELS)
    result = ml_service.train("u1", rows)
    leak = [w for w in result["warnings"] if w["code"] == "label_leakage"]
    assert leak and "mutation_rate_percent" in leak[0]["message"]
    assert result["rule_based_baseline"] is not None  # the rules themselves are the benchmark
    assert result["rule_based_baseline"]["accuracy"] == 1.0


@needs_sklearn
def test_duplicates_removed_so_they_cannot_straddle_train_and_test():
    rows = binary_examples(10, 10)
    result = ml_service.train("u1", rows + rows[:5])
    assert result["data"]["duplicates_removed"] == 5
    assert result["data"]["examples_used"] == 20
    assert "duplicates_removed" in {w["code"] for w in result["warnings"]}


@needs_sklearn
def test_contradictory_labels_rejected():
    rows = binary_examples(10, 10)
    rows.append({**rows[0], "label": "has_indel" if rows[0]["label"] == "snp_only" else "snp_only"})
    with pytest.raises(ml_service.InvalidTrainingDataError, match="different label"):
        ml_service.train("u1", rows)


@needs_sklearn
@pytest.mark.parametrize("rows, message", [
    (binary_examples(2, 2), "at least 6"),
    (binary_examples(10, 0), "only one label"),
    (binary_examples(10, 1), "at least 2 examples"),
])
def test_unusable_training_data_rejected(rows, message):
    with pytest.raises(ml_service.InvalidTrainingDataError, match=message):
        ml_service.train("u1", rows)


@needs_sklearn
def test_bad_inputs_rejected():
    rows = binary_examples(10, 10)
    with pytest.raises(ml_service.InvalidTrainingDataError, match="positive_label"):
        ml_service.train("u1", rows, positive_label="nope")
    with pytest.raises(ml_service.InvalidTrainingDataError, match="Unknown feature"):
        ml_service.train("u1", rows, exclude_features=["colour"])
    bad = [dict(rows[0], sample="ATGX")] + rows[1:]
    with pytest.raises(ml_service.InvalidTrainingDataError, match="Example #1"):
        ml_service.train("u1", bad)


# ============================================================== rule-first predict
def test_predict_without_model_is_rule_based_only():
    result = ml_service.predict("nobody", "ATGCATGC", "ATGTATGC")
    assert result["method"] == "rule-based" and result["ml"] is None
    assert result["rule_based"]["overall_classification"] == "High"


@needs_sklearn
def test_predict_after_training_adds_ml_but_keeps_rule_result():
    ml_service.train("u1", binary_examples(), positive_label="has_indel")
    rng = random.Random(99)
    ref, sample = make_pair(rng, "has_indel")
    result = ml_service.predict("u1", ref, sample)
    assert result["method"] == "rule-based + ml"
    assert result["rule_based"]["overall_classification"] in RULE_LABELS
    assert result["ml"]["label"] == "has_indel"
    assert 0 < result["ml"]["confidence"] <= 1
    assert ml_service.predict("someone-else", ref, sample)["ml"] is None  # models are per user


def test_training_without_sklearn_gives_clear_501(monkeypatch):
    monkeypatch.setattr(ml_service, "sklearn_available", lambda: False)
    with pytest.raises(ml_service.MLNotAvailableError, match="scikit-learn"):
        ml_service.train("u1", binary_examples())


# ====================================================================== HTTP API
def test_status_endpoint(client):
    body = client.get("/api/ml/status").json()
    assert body["features"] == FEATURE_NAMES and body["model_trained"] is False
    assert body["ml_available"] == ml_service.sklearn_available()


@needs_sklearn
def test_train_then_predict_then_delete_over_http(client):
    train = client.post("/api/ml/train", json={
        "examples": binary_examples(), "model": "decision_tree", "positive_label": "has_indel",
    })
    assert train.status_code == 200, train.text
    assert train.json()["test_metrics"]["confusion_matrix"]["labels"]

    pair = make_pair(random.Random(11), "snp_only")
    predict = client.post("/api/ml/predict", json={"reference": pair[0], "sample": pair[1]})
    assert predict.status_code == 200 and predict.json()["method"] == "rule-based + ml"

    assert client.delete("/api/ml/model").status_code == 204
    again = client.post("/api/ml/predict", json={"reference": pair[0], "sample": pair[1]})
    assert again.json()["method"] == "rule-based"


@needs_sklearn
def test_http_errors_use_the_standard_shape(client):
    r = client.post("/api/ml/train", json={"examples": binary_examples(2, 2)})
    assert r.status_code == 422
    assert r.json()["success"] is False and r.json()["error"] == "invalid_training_data"

    r = client.post("/api/ml/train", json={"examples": binary_examples(), "test_size": 0.9})
    assert r.status_code == 422 and r.json()["error"] == "validation_error"

    r = client.post("/api/ml/predict", json={"reference": "ATGX", "sample": "ATGC"})
    assert r.status_code == 400 and r.json()["error"] == "invalid_sequence"


def test_train_503_style_when_sklearn_missing(client, monkeypatch):
    monkeypatch.setattr(ml_service, "sklearn_available", lambda: False)
    r = client.post("/api/ml/train", json={"examples": binary_examples()})
    assert r.status_code == 501 and r.json()["error"] == "ml_not_available"


@pytest.mark.real_auth
@pytest.mark.parametrize("method, path", [
    ("get", "/api/ml/status"), ("post", "/api/ml/train"),
    ("post", "/api/ml/predict"), ("delete", "/api/ml/model"),
])
def test_ml_endpoints_require_login(client, method, path):
    assert getattr(client, method)(path).status_code == 401
