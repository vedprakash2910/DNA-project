
# Local Alignment (Smith-Waterman)

Code: `backend/services/local_alignment.py` | Tests: `backend/tests/test_local_alignment.py`

## 1. Algorithm

Smith-Waterman finds the **best-scoring pair of sub-sequences** (one from the reference,
one from the sample). Everything outside that region is ignored.

## 2. Use case

- A short gene / fragment hidden inside a long sequence.
- Reads with noisy or unrelated ends (adapters, low-quality tails).
- Detecting a shared conserved region (motif, domain) between two otherwise different sequences.
- In this project: report mutations only inside the region that really matches, instead of
  forcing the whole sequence to align (which Needleman-Wunsch does).

## 3. Scoring (same defaults as `global_alignment`)

| Event                      | Score |
| -------------------------- | ----- |
| Match                      | +2    |
| Mismatch                   | -1    |
| Gap (insertion / deletion) | -2    |

Rules: match must be > 0, mismatch and gap must be <= 0 (otherwise "local" has no meaning).

## 4. Dynamic-programming matrix

`dp` has `(m+1) x (n+1)` cells. `dp[i][j]` = best score of a local alignment that
**ends** at `reference[i-1]` and `sample[j-1]`.

## 5. Zero initialization

```
dp[i][0] = 0   for all i
dp[0][j] = 0   for all j
```

Skipping the start of either sequence is free (no `i * gap` penalty as in Needleman-Wunsch).

## 6. Recurrence with zero

```
dp[i][j] = max( 0,
                dp[i-1][j-1] + (match or mismatch),
                dp[i-1][j]   + gap,
                dp[i][j-1]   + gap )
```

The `0` lets a new alignment start at any cell, so no cell is ever negative.

## 7. Highest-score traceback

While filling the matrix keep `max_score, max_i, max_j`. Traceback starts at
`(max_i, max_j)`, **not** at `(m, n)`. Ties: the first maximum found (row-major) is used.
Move order: diagonal, then up, then left.

## 8. Stop at zero

Traceback ends as soon as `dp[i][j] == 0`. That cell is *not* part of the alignment.

## 9. Local aligned region (1-based, inclusive)

```
reference_start = i_stop + 1     reference_end = max_i
sample_start    = j_stop + 1     sample_end    = max_j
```

If the maximum is 0 there is no similar region: empty alignment, score 0.

## 10. Complexity

|       | Cost                                                                              |
| ----- | --------------------------------------------------------------------------------- |
| Time  | O(m * n)                                                                          |
| Space | O(m * n) (O(n) is enough for the score only, but traceback needs the full matrix) |

## 11. Hand example 1 (match +2, mismatch -1, gap -2)

Reference `ACGT` (rows), sample `TACGA` (columns).

|             | - | T | A | C | G           | A |
| ----------- | - | - | - | - | ----------- | - |
| **-** | 0 | 0 | 0 | 0 | 0           | 0 |
| **A** | 0 | 0 | 2 | 0 | 0           | 2 |
| **C** | 0 | 0 | 0 | 4 | 2           | 0 |
| **G** | 0 | 0 | 0 | 2 | **6** | 4 |
| **T** | 0 | 2 | 0 | 0 | 4           | 5 |

Example cells: `dp[2][3]` (C vs C) = `dp[1][2] + 2 = 4`; `dp[3][4]` (G vs G) = `dp[2][3] + 2 = 6`;
`dp[4][1]` (T vs T) = `0 + 2 = 2`.

Highest score = **6** at `(3,4)`. Traceback: `(3,4)` -> `(2,3)` -> `(1,2)` -> `(0,1)` = 0, stop.

```
ACG
ACG      reference 1-3, sample 2-4, no mutations
```

## 12. Hand example 2: local vs global

Reference `GGGACGTGGG`, sample `TTTACGTTTT`.

- Local: `ACGT / ACGT`, score **8**, reference 4-7, sample 4-7.
- Global (Needleman-Wunsch): the whole length is forced to align, score **2**.

## 13. Comparison with Needleman-Wunsch

|                    | Needleman-Wunsch (global)           | Smith-Waterman (local)               |
| ------------------ | ----------------------------------- | ------------------------------------ |
| Aligns             | Whole sequences, end to end         | Best matching sub-region only        |
| First row / column | `i * gap`, `j * gap`            | 0                                    |
| Recurrence         | max(diag, up, left)                 | max(**0**, diag, up, left)     |
| Negative cells     | Yes                                 | No                                   |
| Result score       | `dp[m][n]` (bottom-right)         | Highest value anywhere               |
| Traceback start    | `(m, n)`                          | Cell with the highest score          |
| Traceback end      | `(0, 0)`                          | First cell equal to 0                |
| Output             | Full aligned sequences              | Aligned region + start/end positions |
| Best for           | Similar sequences of similar length | Fragments, noisy ends, motifs        |
| Time / space       | O(m*n) / O(m*n)                   | O(m*n) / O(m*n)                    |

Local score is always >= global score for the same scoring scheme.
