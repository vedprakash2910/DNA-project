"""Main algorithm: aligned reference + sample  ->  list of Variants."""
from .alignment_utils import iter_columns, prepare_alignment
from .sequence_utils import GAP, normalize
from .variant_types import Variant, SNP, INS, classify_run


def call_variants(ref_aln, alt_aln):
    ref_aln, alt_aln = prepare_alignment(ref_aln, alt_aln)
    variants, run = [], None          # run = [start_pos, ref_chars, alt_chars]

    def flush():
        nonlocal run
        if run is not None:
            variants.append(classify_run(*run))
            run = None

    for pos, r, a in iter_columns(ref_aln, alt_aln):
        if r == a:                                   # match
            flush()
        elif r != GAP and a != GAP:                  # mismatch -> SNP
            flush()
            variants.append(Variant(SNP, pos, r, a))
        else:                                        # one side is a gap
            if run is None:
                run = [pos, "", ""]
            if r != GAP:
                run[1] += r
            if a != GAP:
                run[2] += a
    flush()
    return variants


def apply_variants(ref, variants):
    """Rebuild the sample sequence from the ungapped reference + variants."""
    ref = normalize(ref, allow_gap=False)
    out, cur = [], 0                  # cur = reference bases consumed
    for v in sorted(variants, key=lambda v: (v.pos, v.type != INS)):
        if v.type == INS:
            out.append(ref[cur:v.pos]); cur = v.pos; out.append(v.alt)
        else:
            out.append(ref[cur:v.pos - 1])
            if ref[v.pos - 1:v.pos - 1 + len(v.ref)] != v.ref:
                raise ValueError(f"variant {v} does not match reference")
            out.append(v.alt); cur = v.pos - 1 + len(v.ref)
    out.append(ref[cur:])
    return "".join(out)
