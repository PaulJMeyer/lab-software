"""Download genes from public databases, turn known variants into templates and hunt for them."""
import re
from dataclasses import dataclass, field

from app.domain.models import Sample, FragmentTemplate
from app.io.fasta_import import generate_sample_id
from app.io.remote import ensembl, clinvar
from app.services.fragment_service import TemplateMatch, check_template

MIN_RECOGNITION_LENGTH = 20
MAX_RECOGNITION_LENGTH = 60
MAX_TEMPLATE_NAME_LENGTH = 120


def fetch_gene_sample(symbol: str, existing_ids: set[str], species: str = "homo_sapiens") -> Sample:
    """Look up a gene in Ensembl and return it as a new sample (forward-strand genomic sequence)."""
    gene = ensembl.lookup_gene(symbol, species)
    sequence = ensembl.fetch_region_sequence(gene.species, gene.chromosome, gene.start, gene.end)
    return Sample(
        sample_id=generate_sample_id(existing_ids),
        sample_dna=sequence,
        gene_symbol=gene.symbol,
        species=gene.species,
        source_db="Ensembl",
        accession=gene.gene_id,
        chromosome=gene.chromosome,
        region_start=gene.start,
        assembly=gene.assembly,
    )


def chromosome_from_refseq(accession: str) -> str | None:
    """'NC_000017.11' -> '17', 'NC_000023.11' -> 'X'. None for anything else."""
    if accession.startswith("NC_012920"):
        return "MT"
    m = re.fullmatch(r"NC_0000(\d\d)\.\d+", accession)
    if not m:
        return None
    number = int(m.group(1))
    return {23: "X", 24: "Y"}.get(number, str(number))


def _unique_recognition(reference: str, index: int) -> str | None:
    """Shortest sequence (>= MIN length) ending right before `index` that occurs only once in reference."""
    for length in range(MIN_RECOGNITION_LENGTH, MAX_RECOGNITION_LENGTH + 1):
        if length > index:
            return None
        candidate = reference[index - length:index]
        if reference.find(candidate) == index - length and reference.find(candidate, index - length + 1) == -1:
            return candidate
    return None


@dataclass
class VariantImportReport:
    templates: list[FragmentTemplate] = field(default_factory=list)
    skipped_not_snv: int = 0
    skipped_outside_gene: int = 0
    skipped_ref_mismatch: int = 0
    skipped_no_unique_context: int = 0


def build_variant_templates(reference: Sample, variants: list[clinvar.ClinVarVariant]) -> VariantImportReport:
    """
    Turn single-nucleotide variants into templates against a fetched reference sample:
    recognition = unique stretch of reference right before the variant, wildtype = reference base.
    """
    report = VariantImportReport()
    seen_names = set()
    for v in variants:
        accession, position, deleted, inserted = v.spdi.split(":")
        if len(deleted) != 1 or len(inserted) != 1:
            report.skipped_not_snv += 1
            continue
        index = int(position) - reference.region_start + 1  # SPDI positions are 0-based
        if chromosome_from_refseq(accession) != reference.chromosome or not 0 <= index < len(reference.sample_dna):
            report.skipped_outside_gene += 1
            continue
        if reference.sample_dna[index] != deleted.upper():
            report.skipped_ref_mismatch += 1
            continue
        recognition = _unique_recognition(reference.sample_dna, index)
        if recognition is None:
            report.skipped_no_unique_context += 1
            continue
        name = f"{reference.gene_symbol} {v.title}"[:MAX_TEMPLATE_NAME_LENGTH]
        if name in seen_names:
            name = f"{name[:MAX_TEMPLATE_NAME_LENGTH - 15]} [VCV{v.variation_id}]"
        seen_names.add(name)
        report.templates.append(FragmentTemplate(
            name=name,
            recognition_sequence=recognition,
            wildtype_sequence=deleted,
            gene_symbol=reference.gene_symbol,
            source_id=f"ClinVar:{v.variation_id}",
            significance=v.significance,
        ))
    return report


def import_clinvar_templates(reference: Sample, max_results: int = 500) -> VariantImportReport:
    variants = clinvar.fetch_pathogenic_variants(reference.gene_symbol, max_results)
    return build_variant_templates(reference, variants)


@dataclass(frozen=True)
class HuntResult:
    template: FragmentTemplate
    match: TemplateMatch | None  # None = recognition sequence not found in the sample


def hunt_variants(sample_dna: str, templates: list[FragmentTemplate]) -> list[HuntResult]:
    """Check every template against the sample; mutants first."""
    results = [HuntResult(t, check_template(sample_dna, t)) for t in templates]
    order = lambda r: 0 if r.match and not r.match.is_wildtype else (1 if r.match else 2)
    return sorted(results, key=order)
