"""Aligned sequences, gaps and reference indexing."""
from .sequence_utils import GAP, normalize


def prepare_alignment(ref_aln, alt_aln):
    """Normalize both sequences and check they have equal length."""
    ref_aln, alt_aln = normalize(ref_aln), normalize(alt_aln)
    if len(ref_aln) != len(alt_aln):
        raise ValueError("aligned sequences must have equal length "
                         f"({len(ref_aln)} vs {len(alt_aln)})")
    return ref_aln, alt_aln


def iter_columns(ref_aln, alt_aln):
    """Yield (ref_pos, ref_char, alt_char) per column.

    ref_pos is the 1-based position on the ungapped reference, i.e. the count
    of non-gap reference bases seen so far (for a reference gap it is the
    position of the previous reference base; 0 before any base).
    Columns that are a gap in BOTH sequences are skipped.
    """
    ref_pos = 0
    for r, a in zip(ref_aln, alt_aln):
        if r == GAP and a == GAP:
            continue
        if r != GAP:
            ref_pos += 1
        yield ref_pos, r, a


def ungap(seq):
    return seq.replace(GAP, "")
