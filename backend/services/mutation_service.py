
def calculate_metadata(sequence):
    sequence = sequence.upper()

    length = len(sequence)

    a_count = sequence.count("A")
    t_count = sequence.count("T")
    g_count = sequence.count("G")
    c_count = sequence.count("C")

    gc_content = (
        ((g_count + c_count) / length) * 100
        if length > 0 else 0
    )

    return {
        "length": length,
        "A_count": a_count,
        "T_count": t_count,
        "G_count": g_count,
        "C_count": c_count,
        "GC_content": round(gc_content, 2)
    }


def detect_mutations(reference, sample):
    reference = reference.upper()
    sample = sample.upper()

    m = len(reference)
    n = len(sample)

    # Create DP table
    dp = [[0] * (n + 1) for _ in range(m + 1)]

    for i in range(m + 1):
        dp[i][0] = i

    for j in range(n + 1):
        dp[0][j] = j

    # Fill DP table
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            cost = 0 if reference[i - 1] == sample[j - 1] else 1

            dp[i][j] = min(
                dp[i - 1][j] + 1,
                dp[i][j - 1] + 1,
                dp[i - 1][j - 1] + cost
            )

    # Backtracking
    mutations = []
    i = m
    j = n

    while i > 0 or j > 0:

        # When bases match, prefer an equally optimal insertion.
        if (
            i > 0 and j > 0
            and reference[i - 1] == sample[j - 1]
            and j > 0
            and dp[i][j] == dp[i][j - 1] + 1
        ):
            mutations.append({
                "type": "Insertion",
                "position": i + 1,
                "inserted_base": sample[j - 1]
            })
            j -= 1

        # Match
        elif (
            i > 0 and j > 0
            and reference[i - 1] == sample[j - 1]
            and dp[i][j] == dp[i - 1][j - 1]
        ):
            i -= 1
            j -= 1

        # Substitution
        elif (
            i > 0 and j > 0
            and reference[i - 1] != sample[j - 1]
            and dp[i][j] == dp[i - 1][j - 1] + 1
        ):
            mutations.append({
                "type": "SNP",
                "position": i,
                "reference_base": reference[i - 1],
                "sample_base": sample[j - 1]
            })
            i -= 1
            j -= 1

        # Insertion
        elif (
            j > 0
            and dp[i][j] == dp[i][j - 1] + 1
        ):
            mutations.append({
                "type": "Insertion",
                "position": i + 1,
                "inserted_base": sample[j - 1]
            })
            j -= 1

        # Deletion
        elif (
            i > 0
            and dp[i][j] == dp[i - 1][j] + 1
        ):
            mutations.append({
                "type": "Deletion",
                "position": i,
                "deleted_base": reference[i - 1]
            })
            i -= 1

        else:
            raise ValueError("Unable to reconstruct mutation alignment")

    mutations.reverse()

    return mutations


def format_mutations(mutations):
    """Convert detected mutations into a standard report format."""

    formatted = []

    for mutation in mutations:
        kind = mutation["type"]

        if kind == "SNP":
            formatted.append({
                "type": "Substitution",
                "position": mutation["position"],
                "original": mutation["reference_base"],
                "mutated": mutation["sample_base"],
            })

        elif kind == "Insertion":
            formatted.append({
                "type": "Insertion",
                "position": mutation["position"],
                "original": "-",
                "mutated": mutation["inserted_base"],
            })

        elif kind == "Deletion":
            formatted.append({
                "type": "Deletion",
                "position": mutation["position"],
                "original": mutation["deleted_base"],
                "mutated": "-",
            })

    return formatted
