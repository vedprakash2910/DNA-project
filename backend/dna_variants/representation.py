"""Reference -> alternate representation (HGVS-style text)."""
from .variant_types import SNP, INS, DEL


def format_variant(v):
    n = len(v.ref)
    if v.type == SNP:
        return f"{v.pos}{v.ref}>{v.alt}"
    if v.type == DEL:
        return f"{v.pos}del" if n == 1 else f"{v.pos}_{v.pos + n - 1}del"
    if v.type == INS:
        return f"{v.pos}_{v.pos + 1}ins{v.alt}"
    span = f"{v.pos}" if n == 1 else f"{v.pos}_{v.pos + n - 1}"
    return f"{span}delins{v.alt}"


def format_all(variants):
    return [format_variant(v) for v in variants]
