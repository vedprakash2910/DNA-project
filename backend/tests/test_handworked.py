from dna_variants import (call_variants, apply_variants, format_all, Variant,
                          SNP, INS, DEL, INDEL)
from dna_variants.alignment_utils import ungap


def test_snp():                       # ACGT vs ACTT: pos 3 G>T
    assert format_all(call_variants("ACGT", "ACTT")) == ["3G>T"]


def test_two_snps():
    assert format_all(call_variants("ACGTA", "TCGTC")) == ["1A>T", "5A>C"]


def test_deletion():                  # C at pos 2 deleted
    assert format_all(call_variants("ACGT", "A-GT")) == ["2del"]


def test_multibase_deletion():
    assert format_all(call_variants("ACGTA", "A---A")) == ["2_4del"]


def test_insertion():                 # TT inserted after pos 2
    v = call_variants("AC--GT", "ACTTGT")
    assert v == [Variant(INS, 2, "", "TT")]
    assert format_all(v) == ["2_3insTT"]


def test_insertion_at_start():
    assert call_variants("-ACG", "TACG") == [Variant(INS, 0, "", "T")]


def test_indel():                     # C deleted, T inserted at same spot
    v = call_variants("AC-GT", "A-TGT")
    assert v == [Variant(INDEL, 2, "C", "T")]
    assert format_all(v) == ["2delinsT"]


def test_gap_in_both_is_ignored():
    assert call_variants("A-CG", "A-CG") == []
    assert format_all(call_variants("A-CG", "A-TG")) == ["2C>T"]


def test_round_trip():
    cases = [("ACGT", "ACTT"), ("ACGTA", "A---A"), ("AC--GT", "ACTTGT"),
             ("-ACG", "TACG"), ("AC-GT", "A-TGT"), ("ACGTAC", "AT-T-C")]
    for r, a in cases:
        assert apply_variants(ungap(r), call_variants(r, a)) == ungap(a)
