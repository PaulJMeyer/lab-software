import pytest

from app.domain.models import Sample, FragmentTemplate
from app.io.storage_json import save_samples, load_samples
from app.io.template_storage import save_templates, load_templates
from app.io.export import export_samples
import pandas as pd


def test_samples_roundtrip_including_analysis_results(tmp_path):
    path = tmp_path / "nested" / "lab_state.json"
    sample = Sample(sample_id="111111111", sample_dna="ACGT", rna_transcript="ACGU")
    save_samples(path, {sample.sample_id: sample})
    assert load_samples(path) == {"111111111": sample}


def test_templates_roundtrip(tmp_path):
    path = tmp_path / "nested" / "templates.json"
    t = FragmentTemplate(name="Gene X", recognition_sequence="ACGT", wildtype_sequence="TT")
    save_templates(path, {t.name: t})
    assert load_templates(path) == {"Gene X": t}


@pytest.mark.parametrize("load", [load_samples, load_templates])
def test_missing_file_loads_empty(tmp_path, load):
    assert load(tmp_path / "missing.json") == {}


@pytest.mark.parametrize("load, content", [
    (load_samples, '[{"sample_id": "111111111", "sample_dna": "ACGT"},'
                   ' {"sample_id": "111111111", "sample_dna": "TTTT"}]'),
    (load_templates, '[{"name": "X", "recognition_sequence": "A", "wildtype_sequence": "T"},'
                     ' {"name": "X", "recognition_sequence": "G", "wildtype_sequence": "C"}]'),
])
def test_duplicate_keys_in_file_are_rejected(tmp_path, load, content):
    path = tmp_path / "dupes.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        load(path)


@pytest.mark.parametrize("export_format, suffixes", [
    ("both", [".csv", ".xlsx"]), ("csv", [".csv"]), ("xlsx", [".xlsx"]),
])
def test_export_writes_requested_formats(tmp_path, export_format, suffixes):
    samples = [Sample(sample_id="111111111", sample_dna="ACGT")]
    paths = export_samples(samples, tmp_path / "exports", export_format)
    assert [p.suffix for p in paths] == suffixes
    for p in paths:
        df = pd.read_csv(p) if p.suffix == ".csv" else pd.read_excel(p)
        assert df.to_dict("records") == [{"sample_id": 111111111, "sample_dna": "ACGT"}]
