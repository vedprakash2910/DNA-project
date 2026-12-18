
# NCBI Reference Sequence Integration

## Overview

The DNA Mutation Detector backend integrates with the NCBI
E-utilities API to retrieve reference DNA sequences.

## API Endpoint

GET /api/ncbi/reference/{accession}

## Authentication

This endpoint requires a valid Bearer token.

## Query Parameter

| Parameter | Type | Default | Description |
|---|---|---|---|
| refresh | Boolean | false | Fetch a fresh sequence instead of using cache |

## Example Request

GET /api/ncbi/reference/NC_000913.3

## Example Response

{
  "accession": "NC_000913.3",
  "definition": "Reference sequence description",
  "sequence": "ATGC",
  "length": 4
}

## Error Responses

| Status | Error | Description |
|---|---|---|
| 422 | invalid_accession | Invalid accession format |
| 404 | accession_not_found | Accession not found |
| 502 | ncbi_response_error | Unexpected NCBI response |
| 503 | ncbi_unavailable | NCBI service unavailable |

## Caching

Successfully retrieved sequences are cached locally in:

data/ncbi_cache/

The default cache expiry is 30 days.

## Configuration

Optional environment variables:

- NCBI_EMAIL
- NCBI_API_KEY
- NCBI_TIMEOUT
- NCBI_MAX_RETRIES
- NCBI_CACHE_TTL
