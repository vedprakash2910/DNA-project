"""DNA bases, reference/sample sequences, input cleaning and validation."""

BASES = frozenset("ACGT")
GAP = "-"


def normalize(seq, allow_gap=True):
    """Trim whitespace, uppercase, validate.

    - lowercase  -> converted to uppercase
    - empty ""   -> allowed, returns ""
    - invalid    -> ValueError (anything outside A,C,G,T and optionally '-')
    - non-string -> TypeError
    """
    if not isinstance(seq, str):
        raise TypeError("sequence must be a string")
    s = seq.strip().upper()
    allowed = BASES | ({GAP} if allow_gap else set())
    bad = sorted({c for c in s if c not in allowed})
    if bad:
        raise ValueError(f"invalid character(s) {bad} in sequence")
    return s
