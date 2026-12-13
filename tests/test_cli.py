"""Smoke tests: one per command, checking the CLI wiring. Core logic is tested in the service tests."""
from pathlib import Path

import pytest
from click.testing import CliRunner

from app.scripts.cli import cli

ID = "123456789"


@pytest.fixture
def run():
    runner = CliRunner()
    with runner.isolated_filesystem():
        yield lambda *args, input=None: runner.invoke(cli, list(args), input=input)


@pytest.fixture
def run_with_sample(run):
    run("add", "--id", ID, "--dna", "GGACGTTCTGG")
    return run


def test_add_list_search(run_with_sample):
    assert "123456789" in run_with_sample("list").output
    assert "11 bases" in run_with_sample("search", "--id", ID).output


def test_add_reprompts_on_invalid_input(run):
    result = run("add", input="12\n123456789\nACGX\nACGT\n")
    assert "added successfully" in result.output


def test_add_duplicate_shows_error(run_with_sample):
    assert "already exists" in run_with_sample("add", "--id", ID, "--dna", "ACGT").output


def test_update_and_delete(run_with_sample):
    assert "updated successfully" in run_with_sample("update", "--id", ID, "--dna", "TTTT").output
    assert "deleted successfully" in run_with_sample("delete", "--id", ID).output
    assert "No samples available" in run_with_sample("list").output


def test_analyze_stores_result_and_skips_failed_analysis(run_with_sample):
    result = run_with_sample("analyze", "--id", ID, input="1\ny\n2\ny\n1\ny\n")
    assert "Reverse complement: CCAGAACGTCC" in result.output
    assert "does not contain a gene" in result.output
    assert "No further analyses can be performed" in result.output
    assert "Reverse complement: CCAGAACGTCC" in run_with_sample("search", "--id", ID).output


def test_unknown_id_shows_error(run):
    for command in ("search", "analyze", "search-fragment"):
        assert "No sample found" in run(command, "--id", "999999999").output


def test_templates_and_fragment_search(run_with_sample):
    run_with_sample("add-template", "--name", "Gene X", "--recognition", "ACGT", "--wildtype", "TTT")
    assert "Gene X" in run_with_sample("list-templates").output
    assert "Mutant" in run_with_sample("search-fragment", "--id", ID, input="2\n1\n").output
    assert "position(s): 3" in run_with_sample("search-fragment", "--id", ID, input="1\nACGT\n").output


def test_import_fasta(run):
    Path("data/fasta_import").mkdir(parents=True)
    Path("data/fasta_import/s.fasta").write_text(">ok\nACGT\n>bad\nACGX\n")
    result = run("import-fasta")
    assert "1 sample(s) imported, 1 failed" in result.output
    assert "No FASTA files found" in run("import-fasta").output


def test_export(run_with_sample):
    assert run_with_sample("export").output.count("Exported 1 sample(s)") == 2


def test_fetch_gene_and_hunt_variants(run, monkeypatch):
    from app.io.remote import clinvar, ensembl
    from tests.test_gene_service import REFERENCE_DNA, spdi_at, other_base

    gene = ensembl.GeneInfo("ENSG01", "GENEX", "homo_sapiens", "17", 1001, 1400, 1, "GRCh38")
    monkeypatch.setattr(ensembl, "lookup_gene", lambda symbol, species: gene)
    monkeypatch.setattr(ensembl, "fetch_region_sequence", lambda *args: REFERENCE_DNA)
    alt = other_base(REFERENCE_DNA[200])
    monkeypatch.setattr(clinvar, "fetch_pathogenic_variants", lambda symbol, max_results: [
        clinvar.ClinVarVariant("1", "c.100X>Y", "Pathogenic", spdi_at(200, alt))])

    result = run("fetch-gene", "GENEX")
    assert "Added 1 variant template(s) for GENEX" in result.output
    sample_id = result.output.split("as sample '")[1][:9]
    assert "0 mutant, 1 wildtype" in run("hunt-variants", "--id", sample_id).output

    run("update", "--id", sample_id, "--dna", REFERENCE_DNA[:200] + alt + REFERENCE_DNA[201:])
    hunt = run("hunt-variants", "--id", sample_id).output
    assert "MUTANT" in hunt and "c.100X>Y" in hunt


def test_fetch_gene_reports_network_errors(run, monkeypatch):
    from app.io.remote import http

    def unreachable(*args, **kwargs):
        raise http.RemoteError("Could not reach https://rest.ensembl.org")
    monkeypatch.setattr(http, "get_text", unreachable)
    assert "Could not fetch gene 'BRCA1'" in run("fetch-gene", "BRCA1").output
