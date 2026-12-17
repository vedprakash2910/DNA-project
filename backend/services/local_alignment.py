"""
Local Sequence Alignment using the Smith-Waterman Algorithm.

Use case:
    Find the best matching REGION shared by a reference and a sample, even
    when the rest of the sequences is unrelated (e.g. a short gene fragment
    inside a long genome, or a read with noisy / unmatched ends).

Features:
1. Match / Mismatch / Gap scoring
2. Dynamic programming matrix
3. Zero initialization (first row and first column are 0)
4. Recurrence relation with a zero floor
5. Start traceback at the highest score in the matrix
6. Stop traceback when a cell value reaches zero
7. Local aligned region (start / end in both sequences)
8. Mutation comparison inside the local region
9. Time and space complexity
"""


def local_alignment(
    reference,
    sample,
    match_score=2,
    mismatch_score=-1,
    gap_penalty=-2
):
    """
    Perform local alignment using the Smith-Waterman algorithm.

    Parameters:
        reference: Original DNA sequence
        sample: DNA sequence to compare
        match_score: Score for matching bases (must be > 0)
        mismatch_score: Penalty for different bases (must be <= 0)
        gap_penalty: Penalty for insertion/deletion gaps (must be <= 0)

    Returns:
        Dictionary containing the local alignment and mutation information.
        If no positive-scoring region exists, the score is 0 and the
        aligned sequences are empty strings.
    """

    # 1. Normalize and validate input sequences
    reference = reference.upper().strip()
    sample = sample.upper().strip()

    valid_bases = set("ACGTN")

    if not reference or not sample:
        raise ValueError("DNA sequences cannot be empty.")

    if not set(reference).issubset(valid_bases):
        raise ValueError("Reference contains invalid DNA characters.")

    if not set(sample).issubset(valid_bases):
        raise ValueError("Sample contains invalid DNA characters.")

    # Local alignment only makes sense with these scoring signs
    if match_score <= 0:
        raise ValueError("match_score must be positive.")

    if mismatch_score > 0 or gap_penalty > 0:
        raise ValueError("mismatch_score and gap_penalty must be 0 or negative.")

    m = len(reference)
    n = len(sample)

    # 2. Create dynamic programming matrix
    # 3. Zero initialization: row 0 and column 0 stay 0
    dp = [[0 for _ in range(n + 1)] for _ in range(m + 1)]

    max_score = 0
    max_i = 0
    max_j = 0

    # 4. Fill matrix using recurrence relation (with zero floor)
    for i in range(1, m + 1):
        for j in range(1, n + 1):

            if reference[i - 1] == sample[j - 1]:
                diagonal_score = dp[i - 1][j - 1] + match_score
            else:
                diagonal_score = dp[i - 1][j - 1] + mismatch_score

            up_score = dp[i - 1][j] + gap_penalty
            left_score = dp[i][j - 1] + gap_penalty

            dp[i][j] = max(
                0,
                diagonal_score,
                up_score,
                left_score
            )

            # 5. Remember the highest score (first one found wins ties)
            if dp[i][j] > max_score:
                max_score = dp[i][j]
                max_i = i
                max_j = j

    if max_score == 0:
        return {
            "algorithm": "Smith-Waterman Local Alignment",
            "reference": reference,
            "sample": sample,
            "aligned_reference": "",
            "aligned_sample": "",
            "alignment_score": 0,
            "reference_start": None,
            "reference_end": None,
            "sample_start": None,
            "sample_end": None,
            "matches": 0,
            "mismatches": 0,
            "gaps": 0,
            "alignment_length": 0,
            "identity": 0.0,
            "mutations": [],
            "total_mutations": 0,
            "scoring": {
                "match": match_score,
                "mismatch": mismatch_score,
                "gap": gap_penalty
            },
            "dp_matrix": dp,
            "time_complexity": "O(m*n)",
            "space_complexity": "O(m*n)"
        }

    # 6. Traceback: start at the highest-scoring cell, stop at a zero cell
    aligned_reference = []
    aligned_sample = []

    i = max_i
    j = max_j

    while i > 0 and j > 0 and dp[i][j] > 0:

        score = (
            match_score
            if reference[i - 1] == sample[j - 1]
            else mismatch_score
        )

        
        if dp[i][j] == dp[i - 1][j - 1] + score:
            aligned_reference.append(reference[i - 1])
            aligned_sample.append(sample[j - 1])

            i -= 1
            j -= 1

        
        elif dp[i][j] == dp[i - 1][j] + gap_penalty:
            aligned_reference.append(reference[i - 1])
            aligned_sample.append("-")

            i -= 1

        
        elif dp[i][j] == dp[i][j - 1] + gap_penalty:
            aligned_reference.append("-")
            aligned_sample.append(sample[j - 1])

            j -= 1

        else:
            raise ValueError("Traceback failed.")


    aligned_reference.reverse()
    aligned_sample.reverse()

    aligned_reference = "".join(aligned_reference)
    aligned_sample = "".join(aligned_sample)

    # 7. Local aligned region (1-based, inclusive)
    reference_start = i + 1
    reference_end = max_i
    sample_start = j + 1
    sample_end = max_j

    # 8. Statistics and mutation comparison inside the region
    matches = 0
    mismatches = 0
    gaps = 0

    mutations = []
    reference_position = reference_start - 1  # bases of reference consumed

    for ref_base, sample_base in zip(aligned_reference, aligned_sample):

        if ref_base != "-":
            reference_position += 1

        if ref_base == sample_base:
            matches += 1
            continue

        if ref_base == "-":
            gaps += 1
            mutations.append({
                "type": "Insertion",
                "position": reference_position + 1,
                "reference_base": "-",
                "sample_base": sample_base
            })

        elif sample_base == "-":
            gaps += 1
            mutations.append({
                "type": "Deletion",
                "position": reference_position,
                "reference_base": ref_base,
                "sample_base": "-"
            })

        else:
            mismatches += 1
            mutations.append({
                "type": "SNP",
                "position": reference_position,
                "reference_base": ref_base,
                "sample_base": sample_base
            })

    alignment_length = len(aligned_reference)

    # 9. Return complete result
    return {
        "algorithm": "Smith-Waterman Local Alignment",
        "reference": reference,
        "sample": sample,
        "aligned_reference": aligned_reference,
        "aligned_sample": aligned_sample,
        "alignment_score": max_score,
        "reference_start": reference_start,
        "reference_end": reference_end,
        "sample_start": sample_start,
        "sample_end": sample_end,
        "matches": matches,
        "mismatches": mismatches,
        "gaps": gaps,
        "alignment_length": alignment_length,
        "identity": round(matches / alignment_length * 100, 2),
        "mutations": mutations,
        "total_mutations": len(mutations),
        "scoring": {
            "match": match_score,
            "mismatch": mismatch_score,
            "gap": gap_penalty
        },
        "dp_matrix": dp,
        "time_complexity": "O(m*n)",
        "space_complexity": "O(m*n)"
    }


# 10. Example execution
if __name__ == "__main__":

    reference = "TTTACGTAAA"
    sample = "GGACGTCC"

    result = local_alignment(reference, sample)

    print("\nLOCAL SEQUENCE ALIGNMENT (Smith-Waterman)")
    print("-----------------------------------------")

    print("Reference:", result["reference"])
    print("Sample:   ", result["sample"])

    print("\nLocal Aligned Region:")
    print(result["aligned_reference"])
    print(result["aligned_sample"])

    print("\nAlignment Score:", result["alignment_score"])
    print(
        "Reference region:",
        result["reference_start"], "-", result["reference_end"]
    )
    print(
        "Sample region:   ",
        result["sample_start"], "-", result["sample_end"]
    )

    print("\nDetected Mutations:")

    for mutation in result["mutations"]:
        print(mutation)

    print("\nDP Matrix:")

    for row in result["dp_matrix"]:
        print(row)

    print("\nTime Complexity:", result["time_complexity"])
    print("Space Complexity:", result["space_complexity"])