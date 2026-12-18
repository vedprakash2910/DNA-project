from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SequenceCreateRequest(BaseModel):
    """Save one DNA sequence. FASTA text is accepted; it is normalised and
    validated by the service (A, T, G, C only)."""

    name: str = Field(..., min_length=1, max_length=100, description="Label for this sequence")
    kind: Literal["reference", "sample"] = Field(
        default="sample", description="Role of the sequence in an analysis"
    )
    sequence: str = Field(..., description="Raw DNA sequence or FASTA text")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"name": "BRCA1 fragment", "kind": "reference", "sequence": "ATGCATGCATGC"}
        }
    )


class SequenceRenameRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)


class SequenceSummary(BaseModel):
    id: str
    owner_id: str
    name: str
    kind: str
    length: int
    gc_content: float
    checksum: str
    created_at: str


class SequenceDetail(SequenceSummary):
    sequence: str


class SequenceResponse(BaseModel):
    success: bool = True
    message: str = "OK"
    sequence: SequenceDetail


class SequenceListResponse(BaseModel):
    success: bool = True
    total: int
    limit: int
    offset: int
    sequences: list[SequenceSummary]


class MutationItem(BaseModel):
    id: str
    record_id: str
    mutation_no: str
    type: str
    category: str | None = None
    subtype: str | None = None
    position: int
    original: str
    mutated: str
    created_at: str


class MutationListResponse(BaseModel):
    success: bool = True
    total: int
    limit: int
    offset: int
    mutations: list[MutationItem]


class MutationResponse(BaseModel):
    success: bool = True
    message: str = "OK"
    mutation: MutationItem
