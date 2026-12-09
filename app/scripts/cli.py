import click
from pathlib import Path
from pydantic import ValidationError
from app.domain.models import Sample, FragmentTemplate, validate_sample_id_format, validate_sample_dna_format
from app.services.lab_service import LabService
from app.services.template_service import TemplateService
from app.services.analysis_service import remaining_analyses, run_analysis
from app.services.fragment_service import check_template
from app.services.fasta_import_service import import_fasta_directory
from app.io.storage_json import save_samples, load_samples
from app.io.template_storage import save_templates, load_templates
from app.analysis.dna_tools import find_fragment_positions
from app.io.export import export_samples

DATA_PATH = Path("data/lab_state.json")
TEMPLATES_PATH = Path("data/fragment_templates.json")
FASTA_IMPORT_DIR = Path("data/fasta_import")
FASTA_PROCESSED_DIR = FASTA_IMPORT_DIR / "processed"
EXPORT_DIR = Path("data/exports")

def get_service():
    service = LabService()
    loaded = load_samples(DATA_PATH)
    service.set_state(loaded)
    return service

def get_template_service():
    service = TemplateService()
    loaded = load_templates(TEMPLATES_PATH)
    service.set_state(loaded)
    return service

def validate_id_option(ctx, param, value):
    """Click callback: validates the sample ID as it's entered, reprompting on invalid input."""
    try:
        return validate_sample_id_format(value)
    except ValueError as e:
        raise click.BadParameter(str(e))

def validate_dna_option(ctx, param, value):
    """Click callback: validates the DNA sequence as it's entered, reprompting on invalid input."""
    try:
        return validate_sample_dna_format(value)
    except ValueError as e:
        raise click.BadParameter(str(e))

def _dna_value_proc(value):
    """click.prompt value_proc: validates a DNA sequence, reprompting on invalid input."""
    try:
        return validate_sample_dna_format(value)
    except ValueError as e:
        raise click.UsageError(str(e))

@click.group()
def cli():
    """Lab Software CLI"""
    pass

@cli.command()
@click.option("--id", "sample_id", required=True, prompt="Sample ID", callback=validate_id_option, help="Unique sample ID")
@click.option("--dna", "sample_dna", required=True, prompt="DNA sequence", callback=validate_dna_option, help="DNA sequence of the sample")
def add(sample_id, sample_dna):
    """Register a new sample"""
    service = get_service()
    try:
        sample = Sample(sample_id=sample_id, sample_dna=sample_dna)
        service.add_sample(sample)
        save_samples(DATA_PATH, service.get_state())
        click.echo(click.style(f"✓ Sample '{sample_id}' added successfully.", fg="green"))
    except (ValidationError, ValueError) as e:
        click.echo(click.style(f"✗ Error: {e}", fg="red"))

@cli.command(name="list")
def list_samples():
    """List all registered samples"""
    service = get_service()
    samples = service.list_samples()
    if not samples:
        click.echo("No samples available.")
        return
    click.echo(f"\n{'ID':<20} {'DNA length':<12} {'Sequence (preview)'}")
    click.echo("-" * 55)
    for s in samples:
        preview = s.sample_dna[:20] + "..." if len(s.sample_dna) > 20 else s.sample_dna
        click.echo(f"{s.sample_id:<20} {len(s.sample_dna):<12} {preview}")
    click.echo(f"\n{len(samples)} sample(s) total.")

@cli.command()
@click.option("--id", "sample_id", required=True, prompt="Sample ID", callback=validate_id_option, help="Sample ID to update")
@click.option("--dna", "sample_dna", required=True, prompt="New DNA sequence", callback=validate_dna_option, help="New DNA sequence of the sample")
def update(sample_id, sample_dna):
    """Update the DNA sequence of an existing sample"""
    service = get_service()
    try:
        service.update_sample(sample_id, sample_dna)
        save_samples(DATA_PATH, service.get_state())
        click.echo(click.style(f"✓ Sample '{sample_id}' updated successfully.", fg="green"))
    except (ValidationError, ValueError) as e:
        click.echo(click.style(f"✗ Error: {e}", fg="red"))

@cli.command()
@click.option("--id", "sample_id", required=True, prompt="Sample ID", help="Sample ID to delete")
def delete(sample_id):
    """Delete a sample by ID"""
    service = get_service()
    try:
        service.delete_sample(sample_id)
        save_samples(DATA_PATH, service.get_state())
        click.echo(click.style(f"✓ Sample '{sample_id}' deleted successfully.", fg="green"))
    except (ValidationError, ValueError) as e:
        click.echo(click.style(f"✗ Error: {e}", fg="red"))

@cli.command()
@click.option("--id", "sample_id", required=True, prompt="Sample ID", help="Sample ID to search for")
def search(sample_id):
    """Search for a sample by ID"""
    service = get_service()
    sample = service.find_sample(sample_id)
    if sample is None:
        click.echo(click.style(f"✗ No sample found with ID '{sample_id}'.", fg="red"))
        return
    click.echo(f"\nID:       {sample.sample_id}")
    click.echo(f"DNA:      {sample.sample_dna}")
    click.echo(f"Length:   {len(sample.sample_dna)} bases")
    if sample.reverse_complement is not None:
        click.echo(f"Reverse complement: {sample.reverse_complement}")
    if sample.rna_transcript is not None:
        click.echo(f"RNA transcript:     {sample.rna_transcript}")
    if sample.protein is not None:
        click.echo(f"Protein:            {sample.protein}")

@cli.command()
@click.option("--id", "sample_id", required=True, prompt="Sample ID", help="Sample ID to analyze")
def analyze(sample_id):
    """Interactively perform one or more DNA analyses on a sample"""
    service = get_service()
    sample = service.find_sample(sample_id)
    if sample is None:
        click.echo(click.style(f"✗ No sample found with ID '{sample_id}'.", fg="red"))
        return

    failed = set()
    while True:
        remaining = remaining_analyses(sample, skip=failed)

        if not remaining:
            if failed:
                click.echo("No further analyses can be performed for this sample.")
            else:
                click.echo("All analyses have already been performed for this sample.")
            return

        click.echo("\nAvailable analyses:")
        for i, analysis in enumerate(remaining, start=1):
            click.echo(f"{i}. {analysis.label}")

        choice = click.prompt("Select an analysis to perform", type=click.IntRange(1, len(remaining)))
        analysis = remaining[choice - 1]

        try:
            result = run_analysis(sample, analysis)
            save_samples(DATA_PATH, service.get_state())
            click.echo(click.style(f"✓ {analysis.label}: {result}", fg="green"))
        except ValueError as e:
            failed.add(analysis.key)
            click.echo(click.style(f"✗ Error: {e}", fg="red"))

        if not click.confirm("Do you want to perform further analysis?"):
            return

@cli.command(name="import-fasta")
def import_fasta():
    """Import samples from FASTA files placed in data/fasta_import/"""
    service = get_service()
    report = import_fasta_directory(
        service, FASTA_IMPORT_DIR, FASTA_PROCESSED_DIR,
        save=lambda: save_samples(DATA_PATH, service.get_state()),
    )

    if report.files_found == 0:
        click.echo(f"No FASTA files found in '{FASTA_IMPORT_DIR}'.")
        return

    for name in report.empty_files:
        click.echo(click.style(f"✗ {name}: no FASTA records found.", fg="red"))
    for header, sample_id in report.imported:
        click.echo(click.style(f"✓ Imported '{header}' as sample '{sample_id}'.", fg="green"))
    for header, file_name, error in report.failed:
        click.echo(click.style(f"✗ Failed to import '{header}' from {file_name}: {error}", fg="red"))

    click.echo(f"\nImport complete: {len(report.imported)} sample(s) imported, {len(report.failed)} failed.")

@cli.command(name="add-template")
@click.option("--name", "name", required=True, prompt="Template name (e.g. gene name)", help="Name of the template")
@click.option("--recognition", "recognition_sequence", required=True, prompt="Recognition sequence", callback=validate_dna_option, help="DNA sequence to search for in a sample")
@click.option("--wildtype", "wildtype_sequence", required=True, prompt="Wildtype sequence (region directly after the recognition sequence)", callback=validate_dna_option, help="Expected wildtype sequence directly following the recognition sequence")
def add_template(name, recognition_sequence, wildtype_sequence):
    """Create a fragment analysis template (independent of any sample)"""
    service = get_template_service()
    try:
        template = FragmentTemplate(name=name, recognition_sequence=recognition_sequence, wildtype_sequence=wildtype_sequence)
        service.add_template(template)
        save_templates(TEMPLATES_PATH, service.get_state())
        click.echo(click.style(f"✓ Template '{template.name}' added successfully.", fg="green"))
    except (ValidationError, ValueError) as e:
        click.echo(click.style(f"✗ Error: {e}", fg="red"))

@cli.command(name="list-templates")
def list_templates():
    """List all fragment analysis templates"""
    service = get_template_service()
    templates = service.list_templates()
    if not templates:
        click.echo("No templates available. Use 'add-template' to create one.")
        return
    click.echo(f"\n{'Name':<20} {'Recognition sequence':<25} {'Wildtype sequence'}")
    click.echo("-" * 70)
    for t in templates:
        click.echo(f"{t.name:<20} {t.recognition_sequence:<25} {t.wildtype_sequence}")
    click.echo(f"\n{len(templates)} template(s) total.")

@cli.command(name="search-fragment")
@click.option("--id", "sample_id", required=True, prompt="Sample ID", help="Sample ID to search in")
def search_fragment(sample_id):
    """Search a sample for a DNA fragment: either a sequence you enter, or a saved template"""
    service = get_service()
    sample = service.find_sample(sample_id)
    if sample is None:
        click.echo(click.style(f"✗ No sample found with ID '{sample_id}'.", fg="red"))
        return

    mode = click.prompt(
        "Search mode: (1) Enter a sequence  (2) Use a saved template",
        type=click.IntRange(1, 2),
    )

    if mode == 1:
        sequence = click.prompt("Sequence to search for", value_proc=_dna_value_proc)
        positions = find_fragment_positions(sample.sample_dna, sequence)
        if not positions:
            click.echo(click.style(f"✗ Sequence not found in sample '{sample_id}'.", fg="red"))
        else:
            one_based = [p + 1 for p in positions]
            click.echo(click.style(f"✓ Found at position(s): {', '.join(str(p) for p in one_based)}", fg="green"))
        return

    template_service = get_template_service()
    templates = template_service.list_templates()
    if not templates:
        click.echo("No templates available. Use 'add-template' to create one.")
        return

    click.echo("\nAvailable templates:")
    for i, t in enumerate(templates, start=1):
        click.echo(f"{i}. {t.name}")
    choice = click.prompt("Select a template", type=click.IntRange(1, len(templates)))
    template = templates[choice - 1]

    match = check_template(sample.sample_dna, template)
    if match is None:
        click.echo(click.style(
            f"✗ Recognition sequence not found in sample '{sample_id}' "
            "(or not enough sequence remains after the match).", fg="red"
        ))
        return

    status = "Wildtype" if match.is_wildtype else "Mutant"
    click.echo(f"\nTemplate:             {template.name}")
    click.echo(f"Recognition sequence: {template.recognition_sequence}")
    click.echo(f"Region found:         {match.region}")
    click.echo(f"Wildtype reference:   {template.wildtype_sequence}")
    click.echo(click.style(f"Result:               {status}", fg="green" if match.is_wildtype else "yellow"))

@cli.command()
@click.option(
    "--format", "export_format",
    type=click.Choice(["csv", "xlsx", "both"]),
    default="both",
    help="Export format",
)
def export(export_format):
    """Export all samples (ID and DNA sequence) to data/exports/"""
    service = get_service()
    samples = service.list_samples()

    if not samples:
        click.echo("No samples to export.")
        return

    written_paths = export_samples(samples, EXPORT_DIR, export_format)

    for path in written_paths:
        click.echo(click.style(f"✓ Exported {len(samples)} sample(s) to '{path}'.", fg="green"))

if __name__ == "__main__":  # pragma: no cover
    cli()
