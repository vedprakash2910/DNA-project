
from pydantic import BaseModel, Field

class NCBIReferenceResponse(BaseModel):
    accession: str = Field(..., description="NCBI accession ID")
    definition: str = Field(..., description="Reference sequence description")
    sequence: str = Field(..., description="DNA reference sequence")
    length: int = Field(..., ge=1, description="Sequence length")