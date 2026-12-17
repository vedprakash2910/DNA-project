
import pytest

from backend.services.global_alignment import global_alignment


def test_identical_sequences():
    result = global_alignment("ATGC", "ATGC")

    assert result["aligned_reference"] == "ATGC"
    assert result["aligned_sample"] == "ATGC"
    assert result["total_mutations"] == 0


def test_insertion():
    result = global_alignment("ATGC", "ATAGC")

    assert result["total_mutations"] == 1
    assert result["mutations"][0]["type"] == "Insertion"


def test_deletion():
    result = global_alignment("ATAGC", "ATGC")

    assert result["total_mutations"] == 1
    assert result["mutations"][0]["type"] == "Deletion"


def test_substitution():
    result = global_alignment("ACGT", "ATGT")

    assert result["total_mutations"] == 1
    assert result["mutations"][0]["type"] == "SNP"
    assert result["mutations"][0]["position"] == 2


def test_alignment_score():
    result = global_alignment("ATGC", "ATGC")

    assert result["alignment_score"] == 8


def test_invalid_sequence():
    with pytest.raises(ValueError):
        global_alignment("ATGX", "ATGC")


def test_empty_sequence():
    with pytest.raises(ValueError):
        global_alignment("", "ATGC")
