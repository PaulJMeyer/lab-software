"""Parsing of Ensembl and ClinVar responses; HTTP is mocked so tests stay offline."""
from app.io.remote import clinvar, ensembl, http


def test_ensembl_lookup_and_sequence(monkeypatch):
    calls = []
    monkeypatch.setattr(http, "get_json", lambda url, params=None: calls.append(url) or {
        "id": "ENSG00000012048", "display_name": "BRCA1", "species": "homo_sapiens",
        "seq_region_name": "17", "start": 43044295, "end": 43125483, "strand": -1, "assembly_name": "GRCh38",
    })
    monkeypatch.setattr(http, "get_text", lambda url, params=None: calls.append(url) or "acgt\nACGT\n")

    gene = ensembl.lookup_gene("BRCA1")
    sequence = ensembl.fetch_region_sequence("homo_sapiens", "17", 43044295, 43044302)

    assert (gene.gene_id, gene.chromosome, gene.start, gene.strand) == ("ENSG00000012048", "17", 43044295, -1)
    assert sequence == "ACGTACGT"
    assert calls[1].endswith("/sequence/region/homo_sapiens/17:43044295..43044302:1")


def test_clinvar_search_and_summaries(monkeypatch):
    monkeypatch.setattr(clinvar.time, "sleep", lambda s: None)
    monkeypatch.setenv("NCBI_API_KEY", "test-key")
    seen_params = []

    def fake_get_json(url, params=None):
        seen_params.append(params)
        if url.endswith("esearch.fcgi"):
            return {"esearchresult": {"idlist": ["55601", "17661"]}}
        return {"result": {
            "uids": ["55601", "17661"],
            "55601": {"title": "NM_007294.4(BRCA1):c.5096G>A (p.Arg1699Gln)",
                      "germline_classification": {"description": "Pathogenic"},
                      "variation_set": [{"canonical_spdi": "NC_000017.11:43057062:C:T"}]},
            "17661": {"title": "older record", "clinical_significance": {"description": "Likely pathogenic"},
                      "variation_set": [{"variation_name": "no spdi"}]},
        }}

    monkeypatch.setattr(http, "get_json", fake_get_json)
    variants = clinvar.fetch_pathogenic_variants("BRCA1")

    assert variants == [clinvar.ClinVarVariant(
        "55601", "NM_007294.4(BRCA1):c.5096G>A (p.Arg1699Gln)", "Pathogenic", "NC_000017.11:43057062:C:T")]
    assert seen_params[0]["term"] == "BRCA1[gene] AND clinsig_pathogenic[prop]"
    assert seen_params[0]["api_key"] == "test-key"
    assert clinvar._significance({"clinical_significance": {"description": "Likely pathogenic"}}) == "Likely pathogenic"


def test_http_errors_become_remote_errors(monkeypatch):
    import urllib.error
    import pytest

    def fail(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 400, "Bad Request", None, None)
    monkeypatch.setattr(http.urllib.request, "urlopen", fail)
    with pytest.raises(http.RemoteError, match="400 Bad Request from https://rest.ensembl.org/x"):
        http.get_text("https://rest.ensembl.org/x", {"a": "1"})
