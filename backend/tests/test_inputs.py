import pytest
from dna_variants import call_variants


def test_identical():
    assert call_variants("ACGT", "ACGT") == []


def test_empty():
    assert call_variants("", "") == []
    assert call_variants("  ", "") == []


def test_lowercase_and_whitespace():
    assert call_variants("acgt", " ACGT\n") == []


@pytest.mark.parametrize("bad", ["ACXT", "AC GT", "AC1T", "ACNT"])
def test_invalid_characters(bad):
    with pytest.raises(ValueError):
        call_variants(bad, "ACGT")


def test_length_mismatch():
    with pytest.raises(ValueError):
        call_variants("ACG", "AC")


def test_non_string():
    with pytest.raises(TypeError):
        call_variants(None, "ACGT")
