from typing import Literal

from fastapi import APIRouter, Depends, Query, Response

from dependencies import get_current_user
from schemas.dna import ErrorResponse
from schemas.record_schemas import RecordListResponse
from schemas.sequence_schemas import (
    SequenceCreateRequest,
    SequenceListResponse,
    SequenceRenameRequest,
    SequenceResponse,
)
from services import record_service, sequence_service

router = APIRouter(
    prefix="/api/sequences",
    tags=["Saved Sequences"],
    dependencies=[Depends(get_current_user)],
)

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Invalid sequence"},
    401: {"model": ErrorResponse, "description": "Missing, invalid or expired token"},
    403: {"model": ErrorResponse, "description": "Sequence belongs to another user"},
    404: {"model": ErrorResponse, "description": "Sequence not found"},
    409: {"model": ErrorResponse, "description": "You already saved this sequence"},
}


@router.post(
    "",
    status_code=201,
    response_model=SequenceResponse,
    summary="Save a sequence",
    responses={k: _ERRORS[k] for k in (400, 401, 409)},
)
def create_sequence(data: SequenceCreateRequest, current_user: dict = Depends(get_current_user)):
    sequence = sequence_service.create_sequence(
        current_user["id"], data.name, data.kind, data.sequence
    )
    return {"success": True, "message": "Sequence saved", "sequence": sequence}


@router.get(
    "",
    response_model=SequenceListResponse,
    summary="List my sequences (admins see everyone's)",
    responses={401: _ERRORS[401]},
)
def list_sequences(
    kind: Literal["reference", "sample"] | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: dict = Depends(get_current_user),
):
    total, sequences = sequence_service.list_sequences(current_user, kind, limit, offset)
    return {"success": True, "total": total, "limit": limit, "offset": offset, "sequences": sequences}


@router.get(
    "/{sequence_id}",
    response_model=SequenceResponse,
    summary="Get one sequence (owner or admin only)",
    responses={k: _ERRORS[k] for k in (401, 403, 404)},
)
def get_sequence(sequence_id: str, current_user: dict = Depends(get_current_user)):
    sequence = sequence_service.get_authorized_sequence(sequence_id, current_user)
    return {"success": True, "message": "OK", "sequence": sequence}


@router.get(
    "/{sequence_id}/records",
    response_model=RecordListResponse,
    summary="List the saved analyses that used this sequence (owner or admin only)",
    responses={k: _ERRORS[k] for k in (401, 403, 404)},
)
def list_sequence_records(sequence_id: str, current_user: dict = Depends(get_current_user)):
    sequence_service.get_authorized_sequence(sequence_id, current_user)  # raises 404 / 403
    return {"success": True, "records": record_service.list_records_for_sequence(sequence_id, current_user)}


@router.patch(
    "/{sequence_id}",
    response_model=SequenceResponse,
    summary="Rename a sequence (owner or admin only)",
    responses={k: _ERRORS[k] for k in (400, 401, 403, 404)},
)
def rename_sequence(
    sequence_id: str,
    data: SequenceRenameRequest,
    current_user: dict = Depends(get_current_user),
):
    sequence = sequence_service.rename_sequence(sequence_id, current_user, data.name)
    return {"success": True, "message": "Sequence renamed", "sequence": sequence}


@router.delete(
    "/{sequence_id}",
    status_code=204,
    summary="Delete a sequence (owner or admin only)",
    responses={k: _ERRORS[k] for k in (401, 403, 404)},
)
def delete_sequence(sequence_id: str, current_user: dict = Depends(get_current_user)):
    sequence_service.delete_sequence(sequence_id, current_user)
    return Response(status_code=204)