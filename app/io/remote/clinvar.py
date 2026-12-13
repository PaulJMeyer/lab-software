"""
ClinVar via NCBI E-utilities (https://www.ncbi.nlm.nih.gov/books/NBK25501/).
Without an API key NCBI allows 3 requests/second; set NCBI_API_KEY for 10/second.
"""
import os
import time
from dataclasses import dataclass

from app.io.remote import http

EUTILS_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
SUMMARY_BATCH_SIZE = 200
REQUEST_PAUSE_SECONDS = 0.4


@dataclass(frozen=True)
class ClinVarVariant:
    variation_id: str
    title: str
    significance: str
    spdi: str  # canonical SPDI, e.g. "NC_000017.11:43045711:G:A" (0-based position)


def _params(**extra) -> dict:
    params = {"db": "clinvar", "retmode": "json", "tool": "lab-software", **extra}
    api_key = os.environ.get("NCBI_API_KEY")
    if api_key:
        params["api_key"] = api_key
    return params


def search_pathogenic_variant_ids(gene_symbol: str, max_results: int = 500) -> list[str]:
    term = f"{gene_symbol}[gene] AND clinsig_pathogenic[prop]"
    data = http.get_json(f"{EUTILS_URL}/esearch.fcgi", _params(term=term, retmax=max_results))
    return data["esearchresult"]["idlist"]


def _significance(record: dict) -> str:
    for key in ("germline_classification", "clinical_significance"):
        description = (record.get(key) or {}).get("description")
        if description:
            return description
    return "unknown"


def fetch_variant_summaries(ids: list[str]) -> list[ClinVarVariant]:
    variants = []
    for i in range(0, len(ids), SUMMARY_BATCH_SIZE):
        if i:
            time.sleep(REQUEST_PAUSE_SECONDS)
        batch = ids[i:i + SUMMARY_BATCH_SIZE]
        result = http.get_json(f"{EUTILS_URL}/esummary.fcgi", _params(id=",".join(batch)))["result"]
        for uid in result.get("uids", []):
            record = result[uid]
            for variation in record.get("variation_set", []):
                spdi = variation.get("canonical_spdi")
                if spdi:
                    variants.append(ClinVarVariant(uid, record.get("title", uid), _significance(record), spdi))
    return variants


def fetch_pathogenic_variants(gene_symbol: str, max_results: int = 500) -> list[ClinVarVariant]:
    ids = search_pathogenic_variant_ids(gene_symbol, max_results)
    if not ids:
        return []
    time.sleep(REQUEST_PAUSE_SECONDS)
    return fetch_variant_summaries(ids)
