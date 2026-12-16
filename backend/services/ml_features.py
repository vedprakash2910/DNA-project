from services.classification_service import classify_mutations
from services.mutation_service import calculate_metadata, detect_mutations, format_mutations

# Order matters: a feature vector is a list in exactly this order.
FEATURE_NAMES = [
    "total_mutations",
    "mutation_rate_percent",
    "substitutions",
    "insertions",
    "deletions",
    "transitions",
    "transversions",
    "ti_tv_ratio",
    "indel_fraction",
    "length_difference",
    "reference_gc_percent",
    "sample_gc_percent",
    "gc_difference",
]

# These two fully determine the rule-based severity label (Low/Moderate/High).
# If your labels were produced by those rules, keeping them in the feature set
# is DATA LEAKAGE: the model just re-learns the rule instead of learning anything new.
RULE_LEAKING_FEATURES = ("total_mutations", "mutation_rate_percent")


def extract_features(reference, sample):
    """Return ({feature_name: value}, rule_summary) for a validated sequence pair."""
    mutations = format_mutations(detect_mutations(reference, sample))
    _, summary = classify_mutations(mutations, len(reference))

    by_type = summary["by_type"]
    by_subtype = summary["by_subtype"]
    total = summary["total_mutations"]
    indels = by_type["Insertion"] + by_type["Deletion"]

    ref_gc = calculate_metadata(reference)["GC_content"]
    smp_gc = calculate_metadata(sample)["GC_content"]
    ratio = summary["transition_transversion_ratio"]

    features = {
        "total_mutations": float(total),
        "mutation_rate_percent": float(summary["mutation_rate_percent"]),
        "substitutions": float(by_type["Substitution"]),
        "insertions": float(by_type["Insertion"]),
        "deletions": float(by_type["Deletion"]),
        "transitions": float(by_subtype["Transition"]),
        "transversions": float(by_subtype["Transversion"]),
        # No transversions -> ratio is undefined; 0.0 keeps the column numeric.
        "ti_tv_ratio": 0.0 if ratio is None else float(ratio),
        "indel_fraction": round(indels / total, 4) if total else 0.0,
        "length_difference": float(len(sample) - len(reference)),
        "reference_gc_percent": float(ref_gc),
        "sample_gc_percent": float(smp_gc),
        "gc_difference": round(smp_gc - ref_gc, 2),
    }
    return features, summary


def to_vector(features, feature_names=None):
    """Dict -> list in a fixed column order (default: all FEATURE_NAMES)."""
    return [features[name] for name in (feature_names or FEATURE_NAMES)]
