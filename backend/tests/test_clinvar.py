"""ClinVar module tests. No network: E-utilities calls are replaced with fixtures."""
import pytest

from sequence import clinvar_service as cv

RECORD = {
    "uid": "12345",
    "accession": "VCV000012345",
    "accession_version": "VCV000012345.4",
    "title": "NM_000000.1(GENE):c.1A>G (p.Met1Val)",
    "genes": [{"symbol": "GENE", "geneid": "1"}],
    "germline_classification": {
        "description": "Pathogenic",
        "review_status": "criteria provided, single submitter",
        "last_evaluated": "2024/01/01 00:00",
        "trait_set": [{"trait_name": "Example condition"}],
    },
    "variation_set": [{
        "variation_name": "NM_000000.1(GENE):c.1A>G",
        "variant_type": "single nucleotide variant",
        "canonical_spdi": "NC_000001.11:100:A:G",
        "variation_loci": [{"assembly_name": "GRCh38", "chr": "1", "start": "101", "stop": "101"}],
        "variation_xrefs": [{"db_source": "dbSNP", "db_id": "123"}],
    }],
}


@pytest.mark.parametrize("value,kind", [
    ("12345", "variation_id"), ("VCV000012345.4", "vcv"), ("rcv000000012", "rcv"),
    ("SCV000020155.3", "scv"), ("RS113488022", "rsid"),
    ("NM_007294.4(BRCA1):c.5266dup", "hgvs"),
])
def test_classify_identifier(value, kind):
    assert cv.classify_identifier(value)["type"] == kind


@pytest.mark.parametrize("bad", ["", "   ", "hello", "VCV12", None, 5])
def test_bad_identifier(bad):
    with pytest.raises(cv.InvalidClinVarIdentifierError):
        cv.classify_identifier(bad)


def test_found_maps_fields_and_tracks_source(monkeypatch):
    monkeypatch.setattr(cv, "fetch_summary", lambda i: RECORD)
    r = cv.lookup_variant("VCV000012345.4")
    assert r["status"] == "found"
    assert r["classification"]["description"] == "Pathogenic"
    assert r["classification"]["review_stars"] == 1
    assert r["missing_evidence"] == []
    assert r["source"]["database"] == "ClinVar"
    assert r["source"]["record_url"].endswith("/12345/")
    assert r["interpretation"]["level"] == "informational"


def test_missing_evidence_is_not_invented(monkeypatch):
    bare = {"uid": "9", "accession_version": "VCV000000009.1", "title": "x"}
    monkeypatch.setattr(cv, "fetch_summary", lambda i: bare)
    r = cv.lookup_variant("9")
    assert r["classification"]["description"] is None
    assert r["classification"]["evidence_status"] == "not_reported"
    assert "classification.description" in r["missing_evidence"]


def test_not_found_has_no_clinical_fields(monkeypatch):
    monkeypatch.setattr(cv, "search_variation_ids", lambda t, limit=5: [])
    r = cv.lookup_variant("rs1")
    assert r["status"] == "not_found" and r["classification"] is None
    assert cv.to_annotation(r) == []


def test_ambiguous_does_not_guess(monkeypatch):
    monkeypatch.setattr(cv, "search_variation_ids", lambda t, limit=5: ["1", "2"])
    r = cv.lookup_variant("rs1")
    assert r["status"] == "ambiguous" and r["classification"] is None


def test_legacy_clinical_significance_key(monkeypatch):
    old = {**RECORD}
    old["clinical_significance"] = old.pop("germline_classification")
    monkeypatch.setattr(cv, "fetch_summary", lambda i: old)
    assert cv.lookup_variant("12345")["classification"]["description"] == "Pathogenic"


def test_annotation_mapping(monkeypatch):
    monkeypatch.setattr(cv, "fetch_summary", lambda i: RECORD)
    ann = cv.to_annotation(cv.lookup_variant("12345"))[0]
    assert ann["feature_type"] == "clinvar_variant" and ann["gene"] == "GENE"
    assert ann["clinvar_classification"] == "Pathogenic"
    assert ann["interpretation"] == "informational"
