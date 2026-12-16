
from pathlib import Path

from config import MAX_FILE_SIZE, MAX_SEQUENCE_LENGTH
from utils.exceptions import (
    MissingSequenceError,
    ReportSequenceTooLongError,
    InvalidSequenceError,
    InvalidAnnotationError,
    SequenceTooLongError,
)

ALLOWED_EXTENSIONS = {".fasta", ".fa", ".txt"}
ALLOWED_BASES = frozenset("ATGC")
MAX_ANNOTATIONS = 1000

# --------------------------------------------------
# File validation
# --------------------------------------------------

def validate_filename(filename):
    if not filename:
        return False

    name = Path(filename).name
    return name == filename

def validate_file_extension(filename):
    extension = Path(filename).suffix.lower()
    return extension in ALLOWED_EXTENSIONS

def validate_file_size(file_size):
    return file_size <= MAX_FILE_SIZE

def find_invalid_base(sequence: str):
    """Return (index, character) of the first invalid base, or None.

    Index is 0-based.
    """
    for index, base in enumerate(sequence.upper()):
        if base not in ALLOWED_BASES:
            return index, base
    return None

def validate_dna_sequence(sequence):
    sequence = "".join(sequence.upper().split())

    if not sequence:
        return False

    return find_invalid_base(sequence) is None

def validate_sequence_length(sequence: str) -> bool:
    return len(sequence) <= MAX_SEQUENCE_LENGTH

# --------------------------------------------------
# Classification / Report validation
# --------------------------------------------------

def normalize_sequence(raw):
    """Normalize pasted DNA sequence and remove FASTA headers."""
    if raw is None:
        return ""

    lines = [
        line for line in str(raw).splitlines()
        if not line.lstrip().startswith(">")
    ]

    return "".join("".join(lines).split()).upper()

def _find_invalid_base_with_position(sequence):
    """Return invalid character and its 1-based position."""
    for position, base in enumerate(sequence, start=1):
        if base not in ALLOWED_BASES:
            return base, position

    return None

def validate_sequence_pair(reference, sample):
    """Normalize and validate reference and sample sequences."""
    reference = normalize_sequence(reference)
    sample = normalize_sequence(sample)

    if not reference or not sample:
        raise MissingSequenceError(
            "Both reference and sample sequences are required"
        )

    for label, sequence in (
        ("Reference", reference),
        ("Sample", sample),
    ):
        if len(sequence) > MAX_SEQUENCE_LENGTH:
            raise ReportSequenceTooLongError(
                f"{label} sequence is too long ({len(sequence)} bases). "
                f"Maximum allowed is {MAX_SEQUENCE_LENGTH} bases."
            )

        invalid = _find_invalid_base_with_position(sequence)

        if invalid:
            base, position = invalid
            raise InvalidSequenceError(
                f"{label} sequence contains invalid character '{base}' "
                f"at position {position}. Only A, T, G and C are allowed."
            )

    return reference, sample

def validate_annotation_regions(regions, reference_length):
    """Validate annotation regions against the reference sequence."""
    if len(regions) > MAX_ANNOTATIONS:
        raise InvalidAnnotationError(
            f"Too many annotations ({len(regions)}). "
            f"Maximum is {MAX_ANNOTATIONS}."
        )

    cleaned = []

    for index, region in enumerate(regions, start=1):
        name = str(region.get("name", "")).strip()
        start = region.get("start")
        end = region.get("end")
        feature_type = (
            str(region.get("feature_type") or "region").strip() or "region"
        )

        if not name:
            raise InvalidAnnotationError(
                f"Annotation #{index} must have a name"
            )

        if (
            not isinstance(start, int)
            or isinstance(start, bool)
            or not isinstance(end, int)
            or isinstance(end, bool)
        ):
            raise InvalidAnnotationError(
                f"Annotation '{name}' must have integer start and end positions"
            )

        if start < 1 or end < start:
            raise InvalidAnnotationError(
                f"Annotation '{name}' is invalid: "
                "start must be >= 1 and end must be >= start"
            )

        if end > reference_length:
            raise InvalidAnnotationError(
                f"Annotation '{name}' ends at {end}, "
                f"beyond the reference length ({reference_length})"
            )

        cleaned.append({
            "name": name,
            "feature_type": feature_type,
            "start": start,
            "end": end,
        })

    return cleaned
