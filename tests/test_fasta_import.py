from app.io.fasta_import import parse_fasta, generate_sample_id
from app.services.fasta_import_service import import_fasta_directory
from app.services.lab_service import LabService


def test_parse_multi_record_fasta_with_multiline_sequences():
    text = ">gene_1 description\nACGT\n\nTTGG\n>gene_2\nCCCC\n"
    assert parse_fasta(text) == [("gene_1 description", "ACGTTTGG"), ("gene_2", "CCCC")]


def test_parse_text_without_header_returns_nothing():
    assert parse_fasta("ACGT\n") == []


def test_generated_id_is_valid_and_unique(monkeypatch):
    choices = iter("111111111" + "222222222")
    monkeypatch.setattr("app.io.fasta_import.random.choice", lambda _: next(choices))
    assert generate_sample_id({"111111111"}) == "222222222"


def test_import_directory_registers_records_and_moves_files(tmp_path):
    import_dir, processed_dir = tmp_path / "in", tmp_path / "in" / "processed"
    import_dir.mkdir()
    (import_dir / "good.fasta").write_text(">ok\nACGT\n>bad\nACGX\n")
    (import_dir / "empty.fa").write_text("no records here\n")
    (import_dir / "notes.txt").write_text(">ignored\nACGT\n")
    service, saves = LabService(), []

    report = import_fasta_directory(service, import_dir, processed_dir, save=lambda: saves.append(1))

    assert report.files_found == 2
    assert [h for h, _ in report.imported] == ["ok"]
    assert [h for h, _, _ in report.failed] == ["bad"]
    assert report.empty_files == ["empty.fa"]
    assert len(service.list_samples()) == 1
    assert saves == [1]
    assert not (import_dir / "good.fasta").exists()
    assert len(list(processed_dir.glob("*_good.fasta"))) == 1
    assert (import_dir / "empty.fa").exists()
