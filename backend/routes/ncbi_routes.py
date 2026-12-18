
from fastapi import APIRouter, Depends, Query

from dependencies import get_current_user
from schemas.ncbi_schemas import NCBIReferenceResponse
from services.ncbi_service import get_reference_sequence

router = APIRouter(
    prefix="/api/ncbi",
    tags=["NCBI Reference"],
)


@router.get(
    "/reference/{accession}",
    response_model=NCBIReferenceResponse,
)
def get_ncbi_reference(
    accession: str,
    refresh: bool = Query(
        default=False,
        description="Force a fresh fetch from NCBI",
    ),
    current_user=Depends(get_current_user),
):
    """Fetch a reference DNA sequence using its NCBI accession."""

    return get_reference_sequence(
        accession=accession,
        refresh=refresh,
    )
