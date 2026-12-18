"""ClinVar lookup: identifiers, NCBI E-utilities calls, annotation mapping, source tracking.

ClinVar (https://www.ncbi.nlm.nih.gov/clinvar/) is NCBI's public archive of reports
about the relationship between human variants and conditions. This module only RELAYS
what ClinVar reports. It never computes, upgrades, guesses or fills in a clinical
result: anything ClinVar did not return is left as None and listed in
``missing_evidence``. Output is informational and is not a diagnosis.
"""

import json
import logging
import re
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from config import NCBI_API_KEY, NCBI_EMAIL, NCBI_MAX_RETRIES, NCBI_TIMEOUT
from utils.exceptions import AppError

logger = logging.getLogger(__name__)

EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
ESEARCH_URL = f"{EUTILS_BASE}/esearch.fcgi"
ESUMMARY_URL = f"{EUTILS_BASE}/esummary.fcgi"
DATABASE_NAME = "ClinVar"

INTERPRETATION_NOTE = (
    "Informational only. Values are copied from ClinVar as reported by submitters; "
    "this tool does not interpret them or diagnose anything. Clinical decisions need "
    "a qualified professional and the original ClinVar record."
)


# ---------------------------------------------------------------- errors
class InvalidClinVarIdentifierError(AppError):
    status_code = 422
    code = "invalid_clinvar_identifier"


class ClinVarResponseError(AppError):
    status_code = 502
    code = "clinvar_response_error"


class ClinVarUnavailableError(AppError):
    status_code = 503
    code = "clinvar_unavailable"


# ---------------------------------------------------------------- identifiers
# Terminology (see CLINVAR.md):
#   VariationID  numeric ID of one variant record        e.g. 12345
#   VCV          variant-level accession (VariationID)   VCV000012345.4
#   RCV          variant + condition accession           RCV000000012.5
#   SCV          one submitter's submission              SCV000020155.3
#   rsID         dbSNP identifier                        rs113488022
#   HGVS         standard variant name                   NM_007294.4(BRCA1):c.5266dup
_PATTERNS = (
    ("variation_id", re.compile(r"\d{1,12}")),
    ("vcv", re.compile(r"VCV\d{9}(?:\.\d+)?", re.I)),
    ("rcv", re.compile(r"RCV\d{9}(?:\.\d+)?", re.I)),
    ("scv", re.compile(r"SCV\d{9}(?:\.\d+)?", re.I)),
    ("rsid", re.compile(r"rs\d{1,12}", re.I)),
)
_HGVS = re.compile(r"[A-Za-z0-9_.]+(?:\([A-Za-z0-9_-]+\))?:[cgmnpr]\.\S+")


def classify_identifier(value: str) -> dict:
    """Work out what kind of identifier was supplied. Raises on anything unrecognised."""
    if not isinstance(value, str) or not value.strip():
        raise InvalidClinVarIdentifierError("Identifier must be a non-empty string")
    text = value.strip()
    for kind, pattern in _PATTERNS:
        if pattern.fullmatch(text):
            return {"type": kind, "value": text.upper() if kind != "rsid" else text.lower()}
    if _HGVS.fullmatch(text):
        return {"type": "hgvs", "value": text}
    raise InvalidClinVarIdentifierError(
        "Unrecognised identifier. Use a VariationID, VCV/RCV/SCV accession, rsID or HGVS name"
    )


def _vcv_to_variation_id(vcv: str) -> str:
    return str(int(re.match(r"VCV(\d{9})", vcv, re.I).group(1)))


# ---------------------------------------------------------------- API calls
def _get_json(url: str, params: dict) -> dict:
    params = {**params, "retmode": "json", "tool": "DNA_Mutation_Detector"}
    if NCBI_EMAIL:
        params["email"] = NCBI_EMAIL
    if NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY
    request = Request(
        f"{url}?{urlencode(params)}",
        headers={"User-Agent": "DNA-Mutation-Detector/1.0"},
    )
    last_error = None
    for attempt in range(max(1, NCBI_MAX_RETRIES)):
        try:
            with urlopen(request, timeout=NCBI_TIMEOUT) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            last_error = error
            if error.code not in (429, 500, 502, 503, 504):
                raise ClinVarResponseError(f"ClinVar request failed (HTTP {error.code})") from error
        except (URLError, TimeoutError) as error:
            last_error = error
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ClinVarResponseError("ClinVar returned a response that is not valid JSON") from error
        time.sleep(2 ** attempt * 0.5)
    raise ClinVarUnavailableError("ClinVar (NCBI E-utilities) is unavailable") from last_error


def search_variation_ids(term: str, limit: int = 5) -> list:
    """esearch: ClinVar free-text search -> list of VariationID strings (may be empty)."""
    data = _get_json(ESEARCH_URL, {"db": "clinvar", "term": term, "retmax": limit})
    try:
        return [str(i) for i in data["esearchresult"]["idlist"]]
    except (KeyError, TypeError) as error:
        raise ClinVarResponseError("Unexpected ClinVar esearch response") from error


def fetch_summary(variation_id: str) -> dict | None:
    """esummary: one ClinVar record as a dict, or None when ClinVar has no such record."""
    data = _get_json(ESUMMARY_URL, {"db": "clinvar", "id": variation_id})
    result = data.get("result") if isinstance(data, dict) else None
    if not isinstance(result, dict):
        raise ClinVarResponseError("Unexpected ClinVar esummary response")
    record = result.get(str(variation_id))
    if not isinstance(record, dict) or record.get("error"):
        return None
    return record


# ---------------------------------------------------------------- review status
# Documented ClinVar review-status -> star mapping. Unknown text maps to None, not 0.
REVIEW_STARS = {
    "practice guideline": 4,
    "reviewed by expert panel": 3,
    "criteria provided, multiple submitters, no conflicts": 2,
    "criteria provided, single submitter": 1,
    "criteria provided, conflicting classifications": 1,
    "criteria provided, conflicting interpretations": 1,
    "no assertion criteria provided": 0,
    "no classification provided": 0,
    "no classification for the individual variant": 0,
    "no assertion provided": 0,
}


def _clean(value):
    """Empty strings / empty lists / None all mean 'not reported'."""
    if value is None or value == "" or value == [] or value == {}:
        return None
    return value.strip() if isinstance(value, str) else value


def _classification_block(record: dict):
    """Return (block, source_key). Newer ClinVar uses germline_classification;
    older summaries used clinical_significance."""
    for key in ("germline_classification", "clinical_significance"):
        block = record.get(key)
        if isinstance(block, dict):
            return block, key
    return {}, None


# ---------------------------------------------------------------- mapping
def map_summary(record: dict) -> dict:
    """Map a raw esummary record to this project's fields. Nothing is invented."""
    block, block_key = _classification_block(record)
    description = _clean(block.get("description"))
    review_status = _clean(block.get("review_status"))
    last_evaluated = _clean(block.get("last_evaluated"))
    conditions = [
        t.get("trait_name") for t in (block.get("trait_set") or [])
        if isinstance(t, dict) and _clean(t.get("trait_name"))
    ]

    variation_set = [v for v in (record.get("variation_set") or []) if isinstance(v, dict)]
    first = variation_set[0] if variation_set else {}
    hgvs_names = [n for n in (_clean(v.get("variation_name")) for v in variation_set) if n]
    locations = [
        {
            "assembly": loc.get("assembly_name"),
            "chromosome": loc.get("chr"),
            "start": loc.get("start"),
            "stop": loc.get("stop"),
        }
        for loc in (first.get("variation_loci") or []) if isinstance(loc, dict)
    ]
    xrefs = {}
    for x in first.get("variation_xrefs") or []:
        if isinstance(x, dict) and x.get("db_source") and x.get("db_id"):
            xrefs.setdefault(x["db_source"], []).append(x["db_id"])
    genes = [
        {"symbol": g.get("symbol"), "gene_id": g.get("geneid")}
        for g in (record.get("genes") or []) if isinstance(g, dict) and g.get("symbol")
    ]

    stars = REVIEW_STARS.get(review_status.lower()) if review_status else None

    classification = {
        "description": description,
        "review_status": review_status,
        "review_stars": stars,
        "last_evaluated": last_evaluated,
        "conditions": conditions,
        "evidence_status": "reported" if description else "not_reported",
    }
    variant = {
        "variation_id": str(record.get("uid") or "") or None,
        "vcv_accession": _clean(record.get("accession_version") or record.get("accession")),
        "title": _clean(record.get("title")),
        "variant_type": _clean(first.get("variant_type")),
        "hgvs_names": hgvs_names,
        "canonical_spdi": _clean(first.get("canonical_spdi")),
        "genes": genes,
        "locations": locations,
        "xrefs": xrefs,
    }

    missing = []
    if not description:
        missing.append("classification.description")
    if not review_status:
        missing.append("classification.review_status")
    elif stars is None:
        missing.append("classification.review_stars (unrecognised review status text)")
    if not last_evaluated:
        missing.append("classification.last_evaluated")
    if not conditions:
        missing.append("classification.conditions")
    if not genes:
        missing.append("variant.genes")
    if not locations:
        missing.append("variant.locations")
    if not hgvs_names:
        missing.append("variant.hgvs_names")

    return {
        "variant": variant,
        "classification": classification,
        "missing_evidence": missing,
        "source_fields": {
            "classification_block": block_key,
            "uid": "result.<id>.uid",
            "accession": "result.<id>.accession_version",
            "title": "result.<id>.title",
            "description": f"result.<id>.{block_key}.description" if block_key else None,
            "review_status": f"result.<id>.{block_key}.review_status" if block_key else None,
            "last_evaluated": f"result.<id>.{block_key}.last_evaluated" if block_key else None,
            "conditions": f"result.<id>.{block_key}.trait_set[].trait_name" if block_key else None,
            "genes": "result.<id>.genes[].symbol",
            "locations": "result.<id>.variation_set[0].variation_loci[]",
            "hgvs_names": "result.<id>.variation_set[].variation_name",
            "xrefs": "result.<id>.variation_set[0].variation_xrefs[]",
        },
    }


def _source(variation_id: str, how: dict, source_fields: dict) -> dict:
    return {
        "database": DATABASE_NAME,
        "api": "NCBI E-utilities (esearch/esummary, db=clinvar)",
        "record_url": f"https://www.ncbi.nlm.nih.gov/clinvar/variation/{variation_id}/",
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "resolved_by": how,
        "fields_used": source_fields,
    }


# ---------------------------------------------------------------- public API
def lookup_variant(identifier: str) -> dict:
    """Look one variant up in ClinVar.

    Returns ``status`` "found" or "not_found". A "not_found" result carries NO clinical
    fields at all (it is never treated as "benign" or "no evidence of disease").
    """
    ident = classify_identifier(identifier)
    kind = ident["type"]

    if kind == "variation_id":
        variation_id, how = ident["value"], {"method": "direct", "identifier": ident}
    elif kind == "vcv":
        variation_id, how = _vcv_to_variation_id(ident["value"]), {"method": "direct", "identifier": ident}
    else:
        ids = search_variation_ids(ident["value"])
        how = {"method": "esearch", "identifier": ident, "hits": len(ids)}
        if not ids:
            return _not_found(ident, how)
        if len(ids) > 1:
            # Do not guess which record the person meant.
            return {
                "status": "ambiguous",
                "query": ident,
                "candidates": ids,
                "variant": None,
                "classification": None,
                "missing_evidence": [],
                "source": {"database": DATABASE_NAME, "resolved_by": how,
                           "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                "interpretation": {"level": "informational", "note": INTERPRETATION_NOTE},
            }
        variation_id = ids[0]

    record = fetch_summary(variation_id)
    if record is None:
        return _not_found(ident, how)

    mapped = map_summary(record)
    return {
        "status": "found",
        "query": ident,
        "variant": mapped["variant"],
        "classification": mapped["classification"],
        "missing_evidence": mapped["missing_evidence"],
        "source": _source(variation_id, how, mapped["source_fields"]),
        "interpretation": {"level": "informational", "note": INTERPRETATION_NOTE},
    }


def _not_found(ident: dict, how: dict) -> dict:
    return {
        "status": "not_found",
        "query": ident,
        "variant": None,
        "classification": None,
        "missing_evidence": ["no ClinVar record returned for this identifier"],
        "source": {"database": DATABASE_NAME, "resolved_by": how,
                   "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
        "interpretation": {"level": "informational", "note": INTERPRETATION_NOTE},
    }


def to_annotation(result: dict) -> list:
    """Turn a lookup result into annotation dicts for services.annotation_service.

    Returns [] unless a record was found. The ClinVar wording is passed through
    untouched, together with its source.
    """
    if result.get("status") != "found":
        return []
    variant, cls = result["variant"], result["classification"]
    gene = variant["genes"][0]["symbol"] if variant["genes"] else None
    return [{
        "name": variant["title"] or variant["vcv_accession"] or f"ClinVar {variant['variation_id']}",
        "feature_type": "clinvar_variant",
        "gene": gene,
        "clinvar_variation_id": variant["variation_id"],
        "clinvar_accession": variant["vcv_accession"],
        "clinvar_classification": cls["description"],
        "clinvar_review_status": cls["review_status"],
        "clinvar_last_evaluated": cls["last_evaluated"],
        "evidence_status": cls["evidence_status"],
        "missing_evidence": result["missing_evidence"],
        "source": result["source"]["record_url"],
        "retrieved_at": result["source"]["retrieved_at"],
        "interpretation": "informational",
    }]
