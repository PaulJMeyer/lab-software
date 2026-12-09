import pytest
from click.testing import CliRunner

from app.scripts.cli import cli


@pytest.fixture
def runner():
    return CliRunner()


class TestAddCommand:

    def test_add_valid_sample_succeeds(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            assert result.exit_code == 0
            assert "added successfully" in result.output

    def test_add_invalid_dna_via_flag_shows_error(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGTX"])
            assert result.exit_code == 2
            assert "Error" in result.output

    def test_add_invalid_id_via_flag_shows_error(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["add", "--id", "12345", "--dna", "ACGT"])
            assert result.exit_code == 2
            assert "Error" in result.output

    def test_add_duplicate_id_shows_error(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["add", "--id", "123456789", "--dna", "TTTT"])
            assert "Error" in result.output

    def test_add_reprompts_for_invalid_id_before_asking_dna(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["add"], input="12345\n123456789\nACGT\n")
            assert result.exit_code == 0
            assert "added successfully" in result.output
            output_before_dna_prompt = result.output.split("DNA sequence:")[0]
            assert "Sample ID must be exactly 9 characters long" in output_before_dna_prompt

    def test_add_reprompts_for_invalid_dna(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["add"], input="123456789\nXYZ\nACGT\n")
            assert result.exit_code == 0
            assert "added successfully" in result.output
            assert "Invalid characters in DNA sequence" in result.output


class TestListCommand:

    def test_list_with_no_samples(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["list"])
            assert "No samples available" in result.output

    def test_list_shows_added_sample(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["list"])
            assert "123456789" in result.output
            assert "1 sample(s) total" in result.output


class TestUpdateCommand:

    def test_update_existing_sample_succeeds(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["update", "--id", "123456789", "--dna", "TTTT"])
            assert "updated successfully" in result.output

    def test_update_unknown_id_shows_error(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["update", "--id", "999999999", "--dna", "TTTT"])
            assert "Error" in result.output

    def test_update_reprompts_for_invalid_dna(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["update"], input="123456789\nXYZ\nTTTT\n")
            assert result.exit_code == 0
            assert "updated successfully" in result.output
            assert "Invalid characters in DNA sequence" in result.output


class TestDeleteCommand:

    def test_delete_existing_sample_succeeds(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["delete", "--id", "123456789"])
            assert "deleted successfully" in result.output

    def test_delete_unknown_id_shows_error(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["delete", "--id", "999999999"])
            assert "Error" in result.output


class TestSearchCommand:

    def test_search_existing_sample_shows_details(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["search", "--id", "123456789"])
            assert "123456789" in result.output
            assert "ACGT" in result.output

    def test_search_unknown_id_shows_error(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["search", "--id", "999999999"])
            assert "No sample found" in result.output

    def test_search_shows_stored_derived_analyses(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACTGCTGCAGTCAGTCAGTCAGTCGTCATGCATCTTGCTA"])
            runner.invoke(cli, ["analyze", "--id", "123456789"], input="1\nY\n1\nY\n1\nN\n")
            result = runner.invoke(cli, ["search", "--id", "123456789"])
            assert "Reverse complement:" in result.output
            assert "RNA transcript:" in result.output
            assert "Protein:" in result.output

    def test_search_omits_derived_analyses_when_none_performed(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["search", "--id", "123456789"])
            assert "Reverse complement:" not in result.output
            assert "RNA transcript:" not in result.output
            assert "Protein:" not in result.output


class TestAnalyzeCommand:

    def test_analyze_unknown_id_shows_error(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["analyze", "--id", "999999999"])
            assert "No sample found" in result.output

    def test_analyze_shows_menu_of_available_analyses(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["analyze", "--id", "123456789"], input="1\nN\n")
            assert "Reverse complement" in result.output
            assert "Transcription (DNA to RNA)" in result.output
            assert "Translation (RNA to protein)" in result.output

    def test_analyze_performs_selected_analysis_and_stores_result(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["analyze", "--id", "123456789"], input="1\nN\n")
            assert "Reverse complement: ACGT" in result.output
            search_result = runner.invoke(cli, ["search", "--id", "123456789"])
            assert "Reverse complement: ACGT" in search_result.output

    def test_analyze_menu_shrinks_after_each_analysis(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["analyze", "--id", "123456789"], input="1\nY\n1\nN\n")
            # after performing reverse complement, it should not be offered again
            second_menu = result.output.split("Do you want to perform further analysis?")[1]
            assert "Reverse complement" not in second_menu

    def test_analyze_all_performed_shows_completion_message(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACTGCTGCAGTCAGTCAGTCAGTCGTCATGCATCTTGCTA"])
            runner.invoke(cli, ["analyze", "--id", "123456789"], input="1\nY\n1\nY\n1\nN\n")
            result = runner.invoke(cli, ["analyze", "--id", "123456789"])
            assert "All analyses have already been performed" in result.output

    def test_analyze_translation_without_start_codon_shows_error(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "CCCCCCCCCC"])
            result = runner.invoke(cli, ["analyze", "--id", "123456789"], input="3\nN\n")
            assert "does not contain a gene" in result.output

    def test_analyze_failed_translation_is_not_offered_again(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "CCCCCCCCCC"])
            result = runner.invoke(cli, ["analyze", "--id", "123456789"], input="1\nY\n1\nY\n1\nY\n")
            assert result.exit_code == 0
            assert "does not contain a gene" in result.output
            assert result.output.count("Translation (RNA to protein)") == 3
            assert "No further analyses can be performed" in result.output

    def test_analyze_invalid_menu_choice_is_rejected(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["analyze", "--id", "123456789"], input="9\n1\nN\n")
            assert result.exit_code == 0
            assert "Reverse complement: ACGT" in result.output

    def test_analyze_update_resets_available_analyses(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            runner.invoke(cli, ["analyze", "--id", "123456789"], input="1\nY\n1\nY\n1\nN\n")
            runner.invoke(cli, ["update", "--id", "123456789", "--dna", "TTTT"])
            result = runner.invoke(cli, ["analyze", "--id", "123456789"], input="1\nN\n")
            assert "Reverse complement: AAAA" in result.output


class TestImportFastaCommand:

    def test_no_import_directory_shows_message(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["import-fasta"])
            assert "No FASTA files found" in result.output

    def test_imports_single_record(self, runner):
        with runner.isolated_filesystem():
            from pathlib import Path
            Path("data/fasta_import").mkdir(parents=True)
            Path("data/fasta_import/sample.fasta").write_text(">My Sample\nACGT\n")

            result = runner.invoke(cli, ["import-fasta"])

            assert "Imported 'My Sample'" in result.output
            assert "1 sample(s) imported, 0 failed" in result.output

            list_result = runner.invoke(cli, ["list"])
            assert "1 sample(s) total" in list_result.output

    def test_imports_multiple_records_from_one_file(self, runner):
        with runner.isolated_filesystem():
            from pathlib import Path
            Path("data/fasta_import").mkdir(parents=True)
            Path("data/fasta_import/multi.fasta").write_text(
                ">First\nACGT\n>Second\nTTTT\n"
            )

            result = runner.invoke(cli, ["import-fasta"])

            assert "2 sample(s) imported, 0 failed" in result.output

    def test_invalid_record_is_skipped_but_others_still_imported(self, runner):
        with runner.isolated_filesystem():
            from pathlib import Path
            Path("data/fasta_import").mkdir(parents=True)
            Path("data/fasta_import/mixed.fasta").write_text(
                ">Good\nACGT\n>Bad\nACGTX\n"
            )

            result = runner.invoke(cli, ["import-fasta"])

            assert "1 sample(s) imported, 1 failed" in result.output
            assert "Failed to import 'Bad'" in result.output

    def test_file_without_fasta_records_is_reported_and_not_moved(self, runner):
        with runner.isolated_filesystem():
            from pathlib import Path
            Path("data/fasta_import").mkdir(parents=True)
            Path("data/fasta_import/broken.fasta").write_text("no header here\n")

            result = runner.invoke(cli, ["import-fasta"])

            assert "no FASTA records found" in result.output
            assert Path("data/fasta_import/broken.fasta").exists()

    def test_processed_file_is_moved_out_of_import_directory(self, runner):
        with runner.isolated_filesystem():
            from pathlib import Path
            Path("data/fasta_import").mkdir(parents=True)
            Path("data/fasta_import/sample.fasta").write_text(">One\nACGT\n")

            runner.invoke(cli, ["import-fasta"])

            assert not Path("data/fasta_import/sample.fasta").exists()
            processed_files = list(Path("data/fasta_import/processed").glob("*sample.fasta"))
            assert len(processed_files) == 1

    def test_non_fasta_files_are_ignored(self, runner):
        with runner.isolated_filesystem():
            from pathlib import Path
            Path("data/fasta_import").mkdir(parents=True)
            Path("data/fasta_import/notes.txt").write_text("irrelevant")

            result = runner.invoke(cli, ["import-fasta"])

            assert "No FASTA files found" in result.output
            assert Path("data/fasta_import/notes.txt").exists()


class TestAddTemplateCommand:

    def test_add_valid_template_succeeds(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["add-template", "--name", "Gene X", "--recognition", "ACGT", "--wildtype", "TTTT"])
            assert result.exit_code == 0
            assert "added successfully" in result.output

    def test_add_template_invalid_recognition_shows_error(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["add-template", "--name", "Gene X", "--recognition", "ACGTX", "--wildtype", "TTTT"])
            assert result.exit_code == 2
            assert "Error" in result.output

    def test_add_template_duplicate_name_shows_error(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add-template", "--name", "Gene X", "--recognition", "ACGT", "--wildtype", "TTTT"])
            result = runner.invoke(cli, ["add-template", "--name", "Gene X", "--recognition", "GGGG", "--wildtype", "CCCC"])
            assert "Error" in result.output

    def test_add_template_reprompts_for_invalid_recognition_sequence(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["add-template"], input="Gene X\nXYZ\nACGT\nTTTT\n")
            assert result.exit_code == 0
            assert "added successfully" in result.output
            assert "Invalid characters in DNA sequence" in result.output


class TestListTemplatesCommand:

    def test_list_with_no_templates(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["list-templates"])
            assert "No templates available" in result.output

    def test_list_shows_added_template(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add-template", "--name", "Gene X", "--recognition", "ACGT", "--wildtype", "TTTT"])
            result = runner.invoke(cli, ["list-templates"])
            assert "Gene X" in result.output
            assert "1 template(s) total" in result.output


class TestSearchFragmentCommand:

    def test_unknown_sample_shows_error(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["search-fragment", "--id", "999999999"], input="1\nACGT\n")
            assert "No sample found" in result.output

    def test_mode_1_finds_positions(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "AAACGTAAA"])
            result = runner.invoke(cli, ["search-fragment", "--id", "123456789"], input="1\nACGT\n")
            assert "Found at position(s): 3" in result.output

    def test_mode_1_sequence_not_found(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "AAAAAAAA"])
            result = runner.invoke(cli, ["search-fragment", "--id", "123456789"], input="1\nTTTT\n")
            assert "not found" in result.output

    def test_mode_1_reprompts_on_invalid_sequence(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGTACGT"])
            result = runner.invoke(cli, ["search-fragment", "--id", "123456789"], input="1\nXYZ\nACGT\n")
            assert "Invalid characters in DNA sequence" in result.output
            assert "Found at position(s)" in result.output

    def test_mode_2_no_templates_available(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["search-fragment", "--id", "123456789"], input="2\n")
            assert "No templates available" in result.output

    def test_mode_2_detects_wildtype(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "GGACGTTTTTCC"])
            runner.invoke(cli, ["add-template", "--name", "Gene X", "--recognition", "ACGT", "--wildtype", "TTTT"])
            result = runner.invoke(cli, ["search-fragment", "--id", "123456789"], input="2\n1\n")
            assert "Result:               Wildtype" in result.output

    def test_mode_2_detects_mutant(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "GGACGTGGGGCC"])
            runner.invoke(cli, ["add-template", "--name", "Gene X", "--recognition", "ACGT", "--wildtype", "TTTT"])
            result = runner.invoke(cli, ["search-fragment", "--id", "123456789"], input="2\n1\n")
            assert "Result:               Mutant" in result.output

    def test_mode_2_recognition_sequence_not_found(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "GGGGCCCC"])
            runner.invoke(cli, ["add-template", "--name", "Gene X", "--recognition", "ACGT", "--wildtype", "TTTT"])
            result = runner.invoke(cli, ["search-fragment", "--id", "123456789"], input="2\n1\n")
            assert "Recognition sequence not found" in result.output

    def test_invalid_mode_choice_is_rejected(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "AAACGTAAA"])
            result = runner.invoke(cli, ["search-fragment", "--id", "123456789"], input="9\n1\nACGT\n")
            assert result.exit_code == 0
            assert "Found at position(s)" in result.output


class TestExportCommand:

    def test_export_with_no_samples(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["export"])
            assert "No samples to export" in result.output

    def test_export_default_creates_both_formats(self, runner):
        with runner.isolated_filesystem():
            from pathlib import Path
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])

            result = runner.invoke(cli, ["export"])

            assert "Exported 1 sample(s)" in result.output
            csv_files = list(Path("data/exports").glob("*.csv"))
            xlsx_files = list(Path("data/exports").glob("*.xlsx"))
            assert len(csv_files) == 1
            assert len(xlsx_files) == 1

    def test_export_csv_only(self, runner):
        with runner.isolated_filesystem():
            from pathlib import Path
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])

            runner.invoke(cli, ["export", "--format", "csv"])

            assert len(list(Path("data/exports").glob("*.csv"))) == 1
            assert len(list(Path("data/exports").glob("*.xlsx"))) == 0

    def test_export_xlsx_only(self, runner):
        with runner.isolated_filesystem():
            from pathlib import Path
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])

            runner.invoke(cli, ["export", "--format", "xlsx"])

            assert len(list(Path("data/exports").glob("*.csv"))) == 0
            assert len(list(Path("data/exports").glob("*.xlsx"))) == 1

    def test_export_contains_correct_data(self, runner):
        with runner.isolated_filesystem():
            from pathlib import Path
            import pandas as pd
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])

            runner.invoke(cli, ["export", "--format", "csv"])

            csv_file = list(Path("data/exports").glob("*.csv"))[0]
            df = pd.read_csv(csv_file)
            assert df.iloc[0]["sample_id"] == 123456789
            assert df.iloc[0]["sample_dna"] == "ACGT"

    def test_export_invalid_format_is_rejected(self, runner):
        with runner.isolated_filesystem():
            result = runner.invoke(cli, ["export", "--format", "pdf"])
            assert result.exit_code == 2


class TestPersistenceAcrossInvocations:

    def test_data_persists_between_cli_calls(self, runner):
        with runner.isolated_filesystem():
            runner.invoke(cli, ["add", "--id", "123456789", "--dna", "ACGT"])
            result = runner.invoke(cli, ["search", "--id", "123456789"])
            assert "ACGT" in result.output
