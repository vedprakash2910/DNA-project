
"""
Global Sequence Alignment using Needleman-Wunsch Algorithm.

Features:
1. Match / Mismatch / Gap scoring
2. Dynamic programming matrix
3. Matrix initialization
4. Recurrence relation
5. Traceback
6. Aligned sequence output
7. Mutation comparison
8. Time and space complexity
"""

def global_alignment(
    reference,
    sample,
    match_score=2,
    mismatch_score=-1,
    gap_penalty=-2
):
    """
    Perform global alignment using Needleman-Wunsch algorithm.

    Parameters:
        reference: Original DNA sequence
        sample: Mutated DNA sequence
        match_score: Score for matching bases
        mismatch_score: Penalty for different bases
        gap_penalty: Penalty for insertion/deletion gaps

    Returns:
        Dictionary containing alignment and mutation information.
    """

    # 1. Normalize input sequences
    reference = reference.upper().strip()
    sample = sample.upper().strip()

    valid_bases = set("ACGTN")

    if not reference or not sample:
        raise ValueError("DNA sequences cannot be empty.")

    if not set(reference).issubset(valid_bases):
        raise ValueError("Reference contains invalid DNA characters.")

    if not set(sample).issubset(valid_bases):
        raise ValueError("Sample contains invalid DNA characters.")

    m = len(reference)
    n = len(sample)

    # 2. Create dynamic programming matrix
    dp = [[0 for _ in range(n + 1)] for _ in range(m + 1)]

    # 3. Matrix initialization
    # First column: gaps in sample
    for i in range(m + 1):
        dp[i][0] = i * gap_penalty

    # First row: gaps in reference
    for j in range(n + 1):
        dp[0][j] = j * gap_penalty

    # 4. Fill matrix using recurrence relation
    for i in range(1, m + 1):
        for j in range(1, n + 1):

            if reference[i - 1] == sample[j - 1]:
                diagonal_score = (
                    dp[i - 1][j - 1] + match_score
                )
            else:
                diagonal_score = (
                    dp[i - 1][j - 1] + mismatch_score
                )

            up_score = dp[i - 1][j] + gap_penalty

            left_score = dp[i][j - 1] + gap_penalty

            dp[i][j] = max(
                diagonal_score,
                up_score,
                left_score
            )

    # 5. Traceback to generate aligned sequences
    aligned_reference = []
    aligned_sample = []

    i = m
    j = n

    while i > 0 or j > 0:

        # Diagonal: Match or Mismatch
        if i > 0 and j > 0:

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
                continue

        # Up: Deletion in sample
        if i > 0 and dp[i][j] == dp[i - 1][j] + gap_penalty:
            aligned_reference.append(reference[i - 1])
            aligned_sample.append("-")

            i -= 1
            continue

        # Left: Insertion in sample
        if j > 0 and dp[i][j] == dp[i][j - 1] + gap_penalty:
            aligned_reference.append("-")
            aligned_sample.append(sample[j - 1])

            j -= 1
            continue

        raise ValueError("Traceback failed.")

    # Reverse aligned sequences
    aligned_reference.reverse()
    aligned_sample.reverse()

    aligned_reference = "".join(aligned_reference)
    aligned_sample = "".join(aligned_sample)

    # 6. Mutation comparison
    mutations = []
    reference_position = 0

    for ref_base, sample_base in zip(
        aligned_reference, aligned_sample
    ):

        if ref_base != "-":
            reference_position += 1

        if ref_base == sample_base:
            continue

        if ref_base == "-":
            mutations.append({
                "type": "Insertion",
                "position": reference_position + 1,
                "reference_base": "-",
                "sample_base": sample_base
            })

        elif sample_base == "-":
            mutations.append({
                "type": "Deletion",
                "position": reference_position,
                "reference_base": ref_base,
                "sample_base": "-"
            })

        else:
            mutations.append({
                "type": "SNP",
                "position": reference_position,
                "reference_base": ref_base,
                "sample_base": sample_base
            })

    # 7. Return complete result
    return {
        "algorithm": "Needleman-Wunsch Global Alignment",
        "reference": reference,
        "sample": sample,
        "aligned_reference": aligned_reference,
        "aligned_sample": aligned_sample,
        "alignment_score": dp[m][n],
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


# 8. Example execution
if __name__ == "__main__":

    reference = "ATGC"
    sample = "ATAGC"

    result = global_alignment(reference, sample)

    print("\nGLOBAL SEQUENCE ALIGNMENT")
    print("-------------------------")

    print("Reference:", result["reference"])
    print("Sample:", result["sample"])

    print("\nAligned Sequences:")

    print(result["aligned_reference"])
    print(result["aligned_sample"])

    print("\nAlignment Score:", result["alignment_score"])

    print("\nDetected Mutations:")

    for mutation in result["mutations"]:
        print(mutation)

    print("\nTotal Mutations:", result["total_mutations"])

    print("\nDP Matrix:")

    for row in result["dp_matrix"]:
        print(row)

    print("\nTime Complexity:", result["time_complexity"])
    print("Space Complexity:", result["space_complexity"])
