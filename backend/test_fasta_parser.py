
import pytest

from fasta_parser import parse_sequences, SequenceError


def test_basic_sequence():
    text = """>seq1 test gene
acgt ac
GTNN
"""
    records = parse_sequences(text)

    assert len(records) == 1
    assert records[0].sequence == "ACGTACGTNN"
    assert records[0].length == 10


def test_multiple_sequences():
    text = """>seq1
ACGT
>seq2
TTAA
"""
    records = parse_sequences(text)

    assert len(records) == 2
    assert records[0].sequence == "ACGT"
    assert records[1].sequence == "TTAA"


def test_invalid_sequence():
    text = """>seq1
ACGTXYZ
"""
    with pytest.raises(SequenceError):
        parse_sequences(text)


def test_empty_sequence():
    text = """>seq1
"""
    with pytest.raises(SequenceError):
        parse_sequences(text)

