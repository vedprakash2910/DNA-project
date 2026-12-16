from typing import Literal

from pydantic import BaseModel, Field


class LabelledExample(BaseModel):
    """One training row: a reference/sample pair and the label a person gave it."""

    reference: str
    sample: str
    label: str = Field(..., min_length=1, max_length=50)


class TrainRequest(BaseModel):
    examples: list[LabelledExample] = Field(
        ..., description="Labelled reference/sample pairs (at least 6, each label at least twice)."
    )
    model: Literal["logistic_regression", "decision_tree"] = "decision_tree"
    test_size: float = Field(0.25, gt=0.05, lt=0.5, description="Share of data held back for testing")
    random_seed: int = Field(42, description="Makes the train/test split repeatable")
    positive_label: str | None = Field(
        None, description="Binary tasks only: the class precision/recall/F1 are reported for "
                          "(default: the rarer class)"
    )
    balance_classes: bool = Field(True, description="Weight classes inversely to their frequency")
    exclude_features: list[str] = Field(
        default_factory=list, description="Feature names to drop (e.g. to remove label leakage)"
    )


class PredictRequest(BaseModel):
    reference: str
    sample: str


class MLStatusResponse(BaseModel):
    success: bool = True
    ml_available: bool = Field(..., description="Is scikit-learn installed?")
    model_trained: bool = Field(..., description="Has this user trained a model this session?")
    models: list[str]
    features: list[str]
    note: str


class TrainResponse(BaseModel):
    success: bool = True
    message: str
    model: str
    task: str
    features: list[str]
    feature_weights: dict[str, float]
    data: dict
    train_metrics: dict
    test_metrics: dict
    rule_based_baseline: dict | None = None
    warnings: list[dict]


class PredictResponse(BaseModel):
    success: bool = True
    method: str
    rule_based: dict
    ml: dict | None = None
    note: str
