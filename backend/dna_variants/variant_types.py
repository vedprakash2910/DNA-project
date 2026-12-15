"""Variant kinds: SNP, insertion, deletion, indel."""
from dataclasses import dataclass

SNP, INS, DEL, INDEL = "SNP", "INS", "DEL", "INDEL"


@dataclass(frozen=True)
class Variant:
    """One reference -> alternate change.

    pos is 1-based on the UNGAPPED reference.
      SNP   : pos of the changed base, ref/alt = single bases
      DEL   : pos of first deleted base, ref = deleted bases, alt = ""
      INS   : pos of the base AFTER WHICH bases are inserted (0 = start),
              ref = "", alt = inserted bases
      INDEL : delete + insert at the same place, ref and alt both non-empty
    """
    type: str
    pos: int
    ref: str
    alt: str


def classify_run(start, ref_chars, alt_chars):
    """Turn a finished gap run into INS, DEL or INDEL."""
    if ref_chars and alt_chars:
        return Variant(INDEL, start, ref_chars, alt_chars)
    if ref_chars:
        return Variant(DEL, start, ref_chars, "")
    return Variant(INS, start, "", alt_chars)
