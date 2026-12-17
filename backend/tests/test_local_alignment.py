import pytest

from backend.services.global_alignment import global_alignment
from backend.services.local_alignment import local_alignment

def test_identical_sequences():
    result = local_alignment("ATGC", "ATGC")

    assert result["aligned_reference"] == "ATGC"
    assert result["aligned_sample"] == "ATGC"
    assert result["alignment_score"] == 8
    assert result["total_mutations"] == 0
    assert result["identity"] == 100.0


def test_local_region_inside_longer_sequences():
    result = local_alignment("TTTACGTAAA", "GGACGTCC")

    assert result["aligned_reference"] == "ACGT"
    assert result["aligned_sample"] == "ACGT"
    assert result["alignment_score"] == 8
    assert (result["reference_start"], result["reference_end"]) == (4, 7)
    assert (result["sample_start"], result["sample_end"]) == (3, 6)


def test_no_similarity_returns_empty_alignment():
    result = local_alignment("AAAA", "CCCC")

    assert result["alignment_score"] == 0
    assert result["aligned_reference"] == ""
    assert result["aligned_sample"] == ""
    assert result["reference_start"] is None
    assert result["total_mutations"] == 0


def test_substitution_inside_region():
    # ACGTACGT vs ACCTACGT: G>C at reference position 3
    result = local_alignment("ACGTACGT", "ACCTACGT")

    assert result["total_mutations"] == 1
    assert result["mutations"][0]["type"] == "SNP"
    assert result["mutations"][0]["position"] == 3
    assert result["mismatches"] == 1


def test_deletion_and_snp_positions_use_reference_coordinates():
    result = local_alignment("ACGTTACG", "ACGAACG")

    assert result["aligned_reference"] == "ACGTTACG"
    assert result["aligned_sample"] == "ACG-AACG"
    assert result["mutations"][0] == {
        "type": "Deletion",
        "position": 4,
        "reference_base": "T",
        "sample_base": "-",
    }
    assert result["mutations"][1]["type"] == "SNP"
    assert result["mutations"][1]["position"] == 5


def test_mutation_positions_are_offset_by_region_start():
    # region starts at reference position 4, SNP is at reference position 6
    result = local_alignment("TTTACGTAAA", "GGACCTCC")

    snp = [m for m in result["mutations"] if m["type"] == "SNP"]
    assert snp and snp[0]["position"] == 6


# hand-worked
def test_handworked_matrix():
    # reference ACGT, sample TACGA, match +2, mismatch -1, gap -2
    result = local_alignment("ACGT", "TACGA")

    assert result["dp_matrix"] == [
        [0, 0, 0, 0, 0, 0],
        [0, 0, 2, 0, 0, 2],
        [0, 0, 0, 4, 2, 0],
        [0, 0, 0, 2, 6, 4],
        [0, 2, 0, 0, 4, 5],
    ]
    assert result["alignment_score"] == 6
    assert result["aligned_reference"] == "ACG"
    assert result["aligned_sample"] == "ACG"
    assert (result["reference_start"], result["reference_end"]) == (1, 3)
    assert (result["sample_start"], result["sample_end"]) == (2, 4)


# matrix properties / rules
def test_first_row_and_column_are_zero():
    dp = local_alignment("ACGTACGT", "TTACGA")["dp_matrix"]

    assert all(value == 0 for value in dp[0])
    assert all(row[0] == 0 for row in dp)


def test_matrix_never_negative():
    dp = local_alignment("AAAAAA", "CCGGTT")["dp_matrix"]

    assert all(value >= 0 for row in dp for value in row)


def test_score_is_matrix_maximum():
    result = local_alignment("GGGACGTGGG", "TTTACGTTTT")
    flat_max = max(max(row) for row in result["dp_matrix"])

    assert result["alignment_score"] == flat_max


def test_custom_scoring():
    result = local_alignment("ACGT", "ACGT", match_score=3, mismatch_score=-3, gap_penalty=-4)

    assert result["alignment_score"] == 12
    assert result["scoring"] == {"match": 3, "mismatch": -3, "gap": -4}


# comparison with Needleman-Wunsch
def test_local_score_is_never_lower_than_global_score():
    pairs = [("ATGC", "ATAGC"), ("ACGT", "TACGA"), ("AAAA", "CCCC"),
             ("GGGACGTGGG", "TTTACGTTTT")]

    for ref, sample in pairs:
        assert local_alignment(ref, sample)["alignment_score"] >= \
            global_alignment(ref, sample)["alignment_score"]


def test_local_finds_shared_region_where_global_is_poor():
    local = local_alignment("GGGACGTGGG", "TTTACGTTTT")
    global_ = global_alignment("GGGACGTGGG", "TTTACGTTTT")

    assert local["alignment_score"] == 8
    assert global_["alignment_score"] == 2
    assert local["aligned_reference"] == "ACGT"
    assert len(global_["aligned_reference"]) >= 10


def test_same_result_as_global_when_sequences_fully_similar():
    local = local_alignment("ATGCATGC", "ATGCATGC")
    global_ = global_alignment("ATGCATGC", "ATGCATGC")

    assert local["alignment_score"] == global_["alignment_score"]
    assert local["aligned_reference"] == global_["aligned_reference"]


# validation
def test_lowercase_and_whitespace_are_normalized():
    assert local_alignment(" acgt ", "ACGT")["alignment_score"] == 8


def test_invalid_sequence():
    with pytest.raises(ValueError):
        local_alignment("ATGX", "ATGC")

    with pytest.raises(ValueError):
        local_alignment("ATGC", "ATGX")


def test_empty_sequence():
    with pytest.raises(ValueError):
        local_alignment("", "ATGC")

    with pytest.raises(ValueError):
        local_alignment("ATGC", "")


def test_invalid_scoring():
    with pytest.raises(ValueError):
        local_alignment("ATGC", "ATGC", match_score=0)

    with pytest.raises(ValueError):
        local_alignment("ATGC", "ATGC", gap_penalty=1)