
from services.mutation_service import detect_mutations


def test_substitution():
    result = detect_mutations("ATGC", "ATAC")

    assert len(result) == 1
    assert result[0]["type"] == "SNP"
    assert result[0]["position"] == 3


def test_insertion():
    result = detect_mutations("ATGC", "ATAGC")

    assert any(m["type"] == "Insertion" for m in result)


def test_deletion():
    result = detect_mutations("ATAGC", "ATGC")

    assert any(m["type"] == "Deletion" for m in result)


def test_no_mutation():
    result = detect_mutations("ATGC", "ATGC")

    assert len(result) == 0

def test_multiple_substitutions():
    result = detect_mutations("ATGC", "GCAT")

    assert len(result) == 4
    assert all(m["type"] == "SNP" for m in result)


def test_insertion_at_end():
    result = detect_mutations("ATGC", "ATGCA")

    assert result[-1]["type"] == "Insertion"


def test_deletion_at_end():
    result = detect_mutations("ATGCA", "ATGC")

    assert result[-1]["type"] == "Deletion"
def test_multiple_base_insertion():
    reference = "ACGT"
    sample = "ATTCGT"

    result = detect_mutations(reference, sample)

    assert len(result) == 2
    assert all(m["type"] == "Insertion" for m in result)

def test_multiple_base_deletion():
    reference = "ATTCGT"
    sample = "ACGT"

    result = detect_mutations(reference, sample)

    assert len(result) == 2
    assert all(m["type"] == "Deletion" for m in result)
def test_mixed_mutations():
    reference = "ACGTAC"
    sample = "ATGTTAC"

    result = detect_mutations(reference, sample)

    types = [m["type"] for m in result]

    assert "SNP" in types
    assert "Insertion" in types
def test_mutation_positions():
    reference = "ACGT"
    sample = "ATGT"

    result = detect_mutations(reference, sample)

    assert len(result) == 1
    assert result[0]["type"] == "SNP"
    assert result[0]["position"] == 2
    assert result[0]["reference_base"] == "C"
    assert result[0]["sample_base"] == "T"