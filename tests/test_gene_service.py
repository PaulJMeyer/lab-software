import random

import pytest

from app.domain.models import Sample
from app.io.remote import clinvar, ensembl
from app.io.remote.clinvar import ClinVarVariant
from app.services.gene_service import (
    build_variant_templates, chromosome_from_refseq, fetch_gene_sample, hunt_variants,
)

random.seed(7)
REFERENCE_DNA = "".join(random.choice("ACGT") for _ in range(400))
REGION_START = 1001  # genomic position of REFERENCE_DNA[0]


def spdi_at(index, alt, chrom="NC_000017.11", ref=None):
    """SPDI for an SNV at REFERENCE_DNA[index] (SPDI positions are 0-based genomic)."""
    ref = ref or REFERENCE_DNA[index]
    return f"{chrom}:{REGION_START - 1 + index}:{ref}:{alt}"


@pytest.fixture
def reference():
    return Sample(sample_id="111111111", sample_dna=REFERENCE_DNA, gene_symbol="GENEX",
                  chromosome="17", region_start=REGION_START)


def other_base(base):
    return "C" if base != "C" else "G"


@pytest.mark.parametrize("accession, chrom", [
    ("NC_000017.11", "17"), ("NC_000001.11", "1"), ("NC_000023.11", "X"), ("NC_012920.1", "MT"), ("NM_007294.4", None),
])
def test_chromosome_from_refseq(accession, chrom):
    assert chromosome_from_refseq(accession) == chrom


def test_build_variant_templates_keeps_only_usable_snvs(reference):
    variants = [
        ClinVarVariant("1", "good SNV", "Pathogenic", spdi_at(200, other_base(REFERENCE_DNA[200]))),
        ClinVarVariant("2", "deletion", "Pathogenic", f"NC_000017.11:{REGION_START + 50}:AC:A"),
        ClinVarVariant("3", "other chromosome", "Pathogenic", spdi_at(200, "A", chrom="NC_000013.11")),
        ClinVarVariant("4", "outside gene", "Pathogenic", f"NC_000017.11:{REGION_START + 5000}:A:G"),
        ClinVarVariant("5", "wrong ref", "Pathogenic", spdi_at(150, "A", ref=other_base(REFERENCE_DNA[150]))),
        ClinVarVariant("6", "too close to start", "Pathogenic", spdi_at(5, other_base(REFERENCE_DNA[5]))),
    ]
    report = build_variant_templates(reference, variants)

    assert [t.source_id for t in report.templates] == ["ClinVar:1"]
    template = report.templates[0]
    assert template.wildtype_sequence == REFERENCE_DNA[200]
    assert REFERENCE_DNA.endswith(template.recognition_sequence, 0, 200)
    assert (template.gene_symbol, template.significance) == ("GENEX", "Pathogenic")
    assert (report.skipped_not_snv, report.skipped_outside_gene,
            report.skipped_ref_mismatch, report.skipped_no_unique_context) == (1, 2, 1, 1)


def test_hunt_finds_introduced_mutation(reference):
    alt = other_base(REFERENCE_DNA[200])
    templates = build_variant_templates(reference, [
        ClinVarVariant("1", "at 200", "Pathogenic", spdi_at(200, alt)),
        ClinVarVariant("2", "at 300", "Likely pathogenic", spdi_at(300, other_base(REFERENCE_DNA[300]))),
    ]).templates
    patient = REFERENCE_DNA[:200] + alt + REFERENCE_DNA[201:]

    results = hunt_variants(patient, templates)

    assert [(r.template.source_id, r.match.is_wildtype) for r in results] == [("ClinVar:1", False), ("ClinVar:2", True)]
    assert results[0].match.region == alt
    assert hunt_variants("ACGT", templates)[0].match is None


def test_fetch_gene_sample_uses_ensembl_coordinates(monkeypatch):
    gene = ensembl.GeneInfo("ENSG01", "GENEX", "homo_sapiens", "17", 1001, 1400, -1, "GRCh38")
    monkeypatch.setattr(ensembl, "lookup_gene", lambda symbol, species: gene)
    monkeypatch.setattr(ensembl, "fetch_region_sequence", lambda sp, chrom, start, end: REFERENCE_DNA)

    sample = fetch_gene_sample("genex", existing_ids=set())

    assert sample.sample_dna == REFERENCE_DNA
    assert (sample.gene_symbol, sample.accession, sample.chromosome, sample.region_start) == ("GENEX", "ENSG01", "17", 1001)
