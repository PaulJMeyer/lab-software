import click
from pathlib import Path
from pydantic import ValidationError
from app.domain.models import Sample, FragmentTemplate, validate_sample_id_format, validate_sample_dna_format
from app.services.lab_service import LabService
from app.services.template_service import TemplateService
from app.services.analysis_service import remaining_analyses, run_analysis
from app.services.fragment_service import check_template
from app.services.fasta_import_service import import_fasta_directory
from app.services.gene_service import fetch_gene_sample, import_clinvar_templates, hunt_variants
from app.io.remote.http import RemoteError
from app.io.storage_json import save_samples, load_samples
from app.io.template_storage import save_templates, load_templates
from app.analysis.dna_tools import find_fragment_positions
from app.io.export import export_samples

DATA_PATH = Path("data/lab_state.json")
TEMPLATES_PATH = Path("data/fragment_templates.json")
FASTA_IMPORT_DIR = Path("data/fasta_import")
FASTA_PROCESSED_DIR = FASTA_IMPORT_DIR / "processed"
EXPORT_DIR = Path("data/exports")
SEARCH_DNA_PREVIEW = 300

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
    if len(sample.sample_dna) > SEARCH_DNA_PREVIEW:
        click.echo(f"DNA:      {sample.sample_dna[:SEARCH_DNA_PREVIEW]}... (preview)")
    else:
        click.echo(f"DNA:      {sample.sample_dna}")
    click.echo(f"Length:   {len(sample.sample_dna)} bases")
    if sample.gene_symbol is not None:
        click.echo(f"Gene:     {sample.gene_symbol} ({sample.species})")
    if sample.accession is not None:
        location = ""
        if sample.chromosome is not None and sample.region_start is not None:
            end = sample.region_start + len(sample.sample_dna) - 1
            location = f", chr{sample.chromosome}:{sample.region_start}-{end} {sample.assembly or ''}".rstrip()
        click.echo(f"Source:   {sample.source_db} {sample.accession}{location}")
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
@click.option("--gene", "gene_symbol", default=None, help="Only show templates for this gene")
def list_templates(gene_symbol):
    """List all fragment analysis templates"""
    service = get_template_service()
    templates = service.list_templates()
    if gene_symbol:
        templates = [t for t in templates if (t.gene_symbol or "").upper() == gene_symbol.upper()]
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

@cli.command(name="fetch-gene")
@click.argument("symbol")
@click.option("--species", default="homo_sapiens", show_default=True, help="Ensembl species name")
@click.option("--variants/--no-variants", default=True, show_default=True,
              help="Also import known pathogenic ClinVar variants as templates (human only)")
@click.option("--max-variants", default=500, show_default=True, help="Maximum ClinVar records to download")
def fetch_gene(symbol, species, variants, max_variants):
    """Download a gene from Ensembl and register it as a sample (optionally with ClinVar variant templates)"""
    service = get_service()
    try:
        sample = fetch_gene_sample(symbol, set(service.get_state().keys()), species)
    except (RemoteError, KeyError, ValueError) as e:
        click.echo(click.style(f"✗ Could not fetch gene '{symbol}': {e}", fg="red"))
        return
    service.add_sample(sample)
    save_samples(DATA_PATH, service.get_state())
    end = sample.region_start + len(sample.sample_dna) - 1
    click.echo(click.style(
        f"✓ Registered {sample.gene_symbol} ({sample.accession}, chr{sample.chromosome}:{sample.region_start}-{end}, "
        f"{len(sample.sample_dna)} bases) as sample '{sample.sample_id}'.", fg="green"))

    if not variants:
        return
    if species != "homo_sapiens":
        click.echo("ClinVar only covers human variants; skipping variant import.")
        return

    click.echo("Downloading pathogenic variants from ClinVar...")
    try:
        report = import_clinvar_templates(sample, max_variants)
    except (RemoteError, KeyError, ValueError) as e:
        click.echo(click.style(f"✗ Could not import ClinVar variants: {e}", fg="red"))
        return

    template_service = get_template_service()
    added = 0
    for template in report.templates:
        if template_service.find_template(template.name) is None:
            template_service.add_template(template)
            added += 1
    save_templates(TEMPLATES_PATH, template_service.get_state())

    skipped = (report.skipped_not_snv + report.skipped_outside_gene
               + report.skipped_ref_mismatch + report.skipped_no_unique_context)
    click.echo(click.style(f"✓ Added {added} variant template(s) for {sample.gene_symbol}.", fg="green"))
    if skipped:
        click.echo(
            f"  Skipped {skipped}: {report.skipped_not_snv} not single-base, "
            f"{report.skipped_outside_gene} outside the gene, {report.skipped_ref_mismatch} reference mismatch, "
            f"{report.skipped_no_unique_context} no unique context."
        )
    click.echo(f"Next: python -m app.main hunt-variants --id {sample.sample_id}")


@cli.command(name="hunt-variants")
@click.option("--id", "sample_id", required=True, prompt="Sample ID", help="Sample ID to check")
@click.option("--gene", "gene_symbol", default=None,
              help="Gene whose variant templates to use (default: the sample's gene)")
@click.option("--show-all", is_flag=True, help="Also list wildtype and not-found results")
def hunt_variants_command(sample_id, gene_symbol, show_all):
    """Check a sample against all known variant templates of a gene"""
    service = get_service()
    sample = service.find_sample(sample_id)
    if sample is None:
        click.echo(click.style(f"✗ No sample found with ID '{sample_id}'.", fg="red"))
        return
    gene_symbol = gene_symbol or sample.gene_symbol
    if not gene_symbol:
        click.echo(click.style("✗ Sample has no gene. Pass --gene, e.g. --gene BRCA1.", fg="red"))
        return

    templates = [t for t in get_template_service().list_templates()
                 if (t.gene_symbol or "").upper() == gene_symbol.upper()]
    if not templates:
        click.echo(f"No variant templates for {gene_symbol}. Run 'fetch-gene {gene_symbol}' first.")
        return

    results = hunt_variants(sample.sample_dna, templates)
    mutants = [r for r in results if r.match and not r.match.is_wildtype]
    wildtype = [r for r in results if r.match and r.match.is_wildtype]
    not_found = [r for r in results if r.match is None]

    for r in results:
        if r.match is None:
            status, color = "not found", None
        elif r.match.is_wildtype:
            status, color = "wildtype", "green"
        else:
            status, color = f"MUTANT ({r.template.wildtype_sequence}>{r.match.region})", "yellow"
        if show_all or color == "yellow":
            line = f"{status:<18} {r.template.significance or '':<28} {r.template.name}"
            click.echo(click.style(line, fg=color) if color else line)

    click.echo(
        f"\n{gene_symbol}: {len(templates)} known variant(s) checked: {len(mutants)} mutant, "
        f"{len(wildtype)} wildtype, {len(not_found)} not found."
    )
    if mutants:
        click.echo("Research and teaching tool only, not a medical diagnosis.")


if __name__ == "__main__":  # pragma: no cover
    cli()
