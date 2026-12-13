"""Ensembl REST API (https://rest.ensembl.org): gene lookup and genomic sequence. No API key needed."""
from dataclasses import dataclass

from app.io.remote import http

BASE_URL = "https://rest.ensembl.org"


@dataclass(frozen=True)
class GeneInfo:
    gene_id: str
    symbol: str
    species: str
    chromosome: str
    start: int  # 1-based, inclusive
    end: int    # 1-based, inclusive
    strand: int
    assembly: str


def lookup_gene(symbol: str, species: str = "homo_sapiens") -> GeneInfo:
    data = http.get_json(f"{BASE_URL}/lookup/symbol/{species}/{symbol}")
    return GeneInfo(
        gene_id=data["id"],
        symbol=data.get("display_name", symbol),
        species=data.get("species", species),
        chromosome=str(data["seq_region_name"]),
        start=int(data["start"]),
        end=int(data["end"]),
        strand=int(data["strand"]),
        assembly=data.get("assembly_name", ""),
    )


def fetch_region_sequence(species: str, chromosome: str, start: int, end: int) -> str:
    """Forward-strand genomic sequence of chromosome:start..end (1-based, inclusive)."""
    text = http.get_text(f"{BASE_URL}/sequence/region/{species}/{chromosome}:{start}..{end}:1")
    return "".join(text.split()).upper()
