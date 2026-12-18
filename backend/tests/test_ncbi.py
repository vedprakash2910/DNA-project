
import pytest

from services.ncbi_service import (
    _parse_fasta,
    get_reference_sequence,
    validate_accession,
)
from utils.exceptions import (
    AccessionNotFoundError,
    InvalidAccessionError,
    NCBIResponseError,
)


def test_validate_accession():
    assert validate_accession("NC_000913.3") == "NC_000913.3"


def test_validate_accession_with_spaces():
    assert validate_accession(" NC_000913.3 ") == "NC_000913.3"


def test_invalid_accession():
    with pytest.raises(InvalidAccessionError):
        validate_accession("invalid/accession")


def test_parse_fasta():
    fasta = ">NC_000913.3 Escherichia coli\nATGC\nGCTA"

    result = _parse_fasta("NC_000913.3", fasta)

    assert result["accession"] == "NC_000913.3"
    assert result["sequence"] == "ATGCGCTA"
    assert result["length"] == 8


def test_parse_fasta_empty_sequence():
    fasta = ">NC_000913.3 Escherichia coli"

    with pytest.raises(AccessionNotFoundError):
        _parse_fasta("NC_000913.3", fasta)


def test_parse_fasta_invalid_response():
    with pytest.raises(NCBIResponseError):
        _parse_fasta("NC_000913.3", "Invalid response")


def test_get_reference_sequence_invalid_accession():
    with pytest.raises(InvalidAccessionError):
        get_reference_sequence("invalid/accession")
