
"""Fetch and cache reference DNA sequences from NCBI."""

import json
import logging
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from config import (
    NCBI_API_KEY,
    NCBI_CACHE_DIR,
    NCBI_CACHE_TTL,
    NCBI_EMAIL,
    NCBI_MAX_RETRIES,
    NCBI_TIMEOUT,
)
from utils.exceptions import (
    AccessionNotFoundError,
    InvalidAccessionError,
    NCBIResponseError,
    NCBIUnavailableError,
)

logger = logging.getLogger(__name__)

NCBI_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

def validate_accession(accession: str) -> str:
    """Validate an NCBI accession before using it in a request."""

    accession = accession.strip()

    if not re.fullmatch(r"[A-Za-z0-9_.]+", accession):
        raise InvalidAccessionError("Invalid NCBI accession format")

    return accession

def _cache_path(accession: str) -> str:
    """Return the local JSON cache path for an accession."""

    safe_name = accession.replace(".", "_")
    return os.path.join(NCBI_CACHE_DIR, f"{safe_name}.json")

def _read_cache(accession: str):
    """Return cached data if it exists and has not expired."""

    path = _cache_path(accession)

    if not os.path.isfile(path):
        return None

    try:
        with open(path, "r", encoding="utf-8") as file:
            cached = json.load(file)

        saved_at = cached.get("cached_at", 0)

        if time.time() - saved_at <= NCBI_CACHE_TTL:
            return cached.get("data")

    except (OSError, json.JSONDecodeError, TypeError):
        logger.warning("Could not read NCBI cache for %s", accession)

    return None

def _write_cache(accession: str, data: dict) -> None:
    """Save fetched data as a JSON cache file."""

    os.makedirs(NCBI_CACHE_DIR, exist_ok=True)

    cached = {
        "cached_at": time.time(),
        "data": data,
    }

    path = _cache_path(accession)

    with open(path, "w", encoding="utf-8") as file:
        json.dump(cached, file, indent=2)

def _parse_fasta(accession: str, fasta_text: str) -> dict:
    """Convert an NCBI FASTA response into structured data."""

    lines = fasta_text.strip().splitlines()

    if not lines or not lines[0].startswith(">"):
        raise NCBIResponseError("NCBI returned an invalid FASTA response")

    definition = lines[0][1:].strip()
    sequence = "".join(
        line.strip() for line in lines[1:]
    ).upper()

    if not sequence:
        raise AccessionNotFoundError(
            f"No DNA sequence found for accession {accession}"
        )

    if not re.fullmatch(r"[A-Z]+", sequence):
        raise NCBIResponseError(
            "NCBI returned unexpected sequence characters"
        )

    return {
        "accession": accession,
        "definition": definition,
        "sequence": sequence,
        "length": len(sequence),
    }

def _fetch_from_ncbi(accession: str) -> dict:
    """Fetch a FASTA sequence from the NCBI E-utilities API."""

    params = {
        "db": "nuccore",
        "id": accession,
        "rettype": "fasta",
        "retmode": "text",
        "tool": "DNA_Mutation_Detector",
    }

    if NCBI_EMAIL:
        params["email"] = NCBI_EMAIL

    if NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY

    url = f"{NCBI_URL}?{urlencode(params)}"

    request = Request(
        url,
        headers={"User-Agent": "DNA-Mutation-Detector/1.0"},
    )

    for attempt in range(NCBI_MAX_RETRIES):
        try:
            with urlopen(request, timeout=NCBI_TIMEOUT) as response:
                fasta_text = response.read().decode("utf-8")

            if "Error" in fasta_text[:200]:
                raise AccessionNotFoundError(
                    f"NCBI could not find accession {accession}"
                )

            return _parse_fasta(accession, fasta_text)

        except HTTPError as error:
            if error.code == 400:
                raise AccessionNotFoundError(
                    f"Accession {accession} was not found"
                ) from None

            if error.code not in (429, 500, 502, 503, 504):
                raise NCBIResponseError(
                    "NCBI returned an unexpected HTTP error"
                ) from None

            logger.warning(
                "NCBI HTTP error %s on attempt %d",
                error.code,
                attempt + 1,
            )

        except (URLError, TimeoutError, OSError):
            logger.warning(
                "NCBI connection failed on attempt %d",
                attempt + 1,
            )

        if attempt < NCBI_MAX_RETRIES - 1:
            time.sleep(2 ** attempt)

    raise NCBIUnavailableError(
        "NCBI service is currently unavailable. Please try again later."
    )

def get_reference_sequence(
    accession: str,
    refresh: bool = False,
) -> dict:
    """Get a reference sequence from cache or NCBI."""

    accession = validate_accession(accession)

    if not refresh:
        cached_data = _read_cache(accession)

        if cached_data is not None:
            return cached_data

    data = _fetch_from_ncbi(accession)

    try:
        _write_cache(accession, data)
    except OSError:
        logger.warning("Could not save NCBI cache for %s", accession)

    return data