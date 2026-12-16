"""Optional ML classification endpoints. The rule-based classifier stays the default."""

from fastapi import APIRouter, Depends, Response

from dependencies import get_current_user
from schemas.dna import ErrorResponse
from schemas.ml_schemas import (
    MLStatusResponse,
    PredictRequest,
    PredictResponse,
    TrainRequest,
    TrainResponse,
)
from services import ml_services as ml_service
from services.ml_features import FEATURE_NAMES

router = APIRouter(
    prefix="/api/ml",
    tags=["Machine Learning (optional)"],
    dependencies=[Depends(get_current_user)],
)

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Missing or invalid sequence"},
    401: {"model": ErrorResponse, "description": "Missing, invalid or expired token"},
    413: {"model": ErrorResponse, "description": "Sequence too long"},
    422: {"model": ErrorResponse, "description": "Invalid request or unusable training data"},
    501: {"model": ErrorResponse, "description": "scikit-learn is not installed"},
}


@router.get(
    "/status",
    response_model=MLStatusResponse,
    summary="Is the optional ML classifier available?",
    responses={401: _ERRORS[401]},
)
def status(user: dict = Depends(get_current_user)):
    available = ml_service.sklearn_available()
    return {
        "success": True,
        "ml_available": available,
        "model_trained": ml_service.has_model(user["id"]),
        "models": list(ml_service.MODEL_NAMES),
        "features": FEATURE_NAMES,
        "note": (
            "Rule-based classification (/api/dna/classify) always works. ML needs "
            "scikit-learn AND labelled data."
            if not available else
            "ML is optional: train it only if you have labelled data."
        ),
    }


@router.post(
    "/train",
    response_model=TrainResponse,
    summary="Train and evaluate a classifier on labelled data",
    description=(
        "Splits the labelled examples (stratified train/test), trains a decision tree or "
        "logistic regression on the train part, and reports accuracy, precision, recall, F1 "
        "and the confusion matrix on the held-out test part, plus warnings about class "
        "imbalance and data leakage. The model is kept in memory for this user only "
        "(lost on server restart)."
    ),
    responses={k: _ERRORS[k] for k in (401, 422, 501)},
)
def train(data: TrainRequest, user: dict = Depends(get_current_user)):
    return ml_service.train(
        user_id=user["id"],
        examples=[example.model_dump() for example in data.examples],
        model_name=data.model,
        test_size=data.test_size,
        seed=data.random_seed,
        positive_label=data.positive_label,
        balance_classes=data.balance_classes,
        exclude_features=data.exclude_features,
    )


@router.post(
    "/predict",
    response_model=PredictResponse,
    summary="Classify a pair: rule-based first, ML second if a model exists",
    responses={k: _ERRORS[k] for k in (400, 401, 413, 422)},
)
def predict(data: PredictRequest, user: dict = Depends(get_current_user)):
    return ml_service.predict(user["id"], data.reference, data.sample)


@router.delete(
    "/model",
    status_code=204,
    summary="Forget my trained model",
    responses={401: _ERRORS[401]},
)
def delete_model(user: dict = Depends(get_current_user)):
    ml_service.clear_model(user["id"])
    return Response(status_code=204)
