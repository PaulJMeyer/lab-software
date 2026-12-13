from typing import Optional
from pydantic import BaseModel, Field, field_validator

VALID_DNA_CHARS = set("ACGTNRYKMSWBDHV-")

IUPAC_COMPLEMENT = {
    "A": "T", "T": "A", "G": "C", "C": "G", "N": "N",
    "R": "Y", "Y": "R", "K": "M", "M": "K", "S": "S", "W": "W",
    "B": "V", "V": "B", "D": "H", "H": "D", "-": "-",
}


def validate_sample_id_format(value: str) -> str:
    """Validate a sample ID and return it. Raises ValueError if invalid."""
    if not value:
        raise ValueError("Sample ID must not be empty.")
    if len(value) != 9:
        raise ValueError(f"Sample ID must be exactly 9 characters long, was: {len(value)}")
    if not value.isdigit() or "0" in value:
        raise ValueError("Sample ID must only contain digits 1-9 (no 0).")
    return value


def validate_sample_dna_format(value: str) -> str:
    """Validate a DNA sequence and return it normalized to uppercase. Raises ValueError if invalid."""
    if not value:
        raise ValueError("DNA sequence must not be empty.")
    normalized = value.upper()
    invalid = set(normalized) - VALID_DNA_CHARS
    if invalid:
        raise ValueError(f"Invalid characters in DNA sequence: {', '.join(sorted(invalid))}")
    return normalized


def validate_template_name_format(value: str) -> str:
    """Validate a fragment template name and return it. Raises ValueError if invalid."""
    stripped = value.strip()
    if not stripped:
        raise ValueError("Template name must not be empty.")
    return stripped


class Sample(BaseModel):
    sample_id: str
    sample_dna: str
    reverse_complement: Optional[str] = None
    rna_transcript: Optional[str] = None
    protein: Optional[str] = None
    # Source metadata, set when a sample is downloaded from a database (e.g. via 'fetch-gene')
    gene_symbol: Optional[str] = None
    species: Optional[str] = None
    source_db: Optional[str] = None
    accession: Optional[str] = None
    chromosome: Optional[str] = None
    region_start: Optional[int] = None  # 1-based genomic position of the first base (forward strand)
    assembly: Optional[str] = None

    @field_validator("sample_id")
    @classmethod
    def validate_sample_id(cls, value: str) -> str:
        return validate_sample_id_format(value)

    @field_validator("sample_dna")
    @classmethod
    def validate_sample_dna(cls, value: str) -> str:
        return validate_sample_dna_format(value)

    def __repr__(self):
        return str((self.sample_id, len(self.sample_dna)))


class FragmentTemplate(BaseModel):
    """
    A reusable template for fragment/mutation analysis: a recognition
    sequence to search for in a sample, and the expected wildtype sequence
    of the region directly following it. Used by the 'search-fragment'
    CLI command to determine whether a sample matches wildtype or carries
    a mutation at that position.
    """
    name: str = Field(min_length=1)
    recognition_sequence: str
    wildtype_sequence: str
    # Set for templates generated from a variant database (e.g. ClinVar via 'fetch-gene')
    gene_symbol: Optional[str] = None
    source_id: Optional[str] = None
    significance: Optional[str] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return validate_template_name_format(value)

    @field_validator("recognition_sequence")
    @classmethod
    def validate_recognition_sequence(cls, value: str) -> str:
        return validate_sample_dna_format(value)

    @field_validator("wildtype_sequence")
    @classmethod
    def validate_wildtype_sequence(cls, value: str) -> str:
        return validate_sample_dna_format(value)
