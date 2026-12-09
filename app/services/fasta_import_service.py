from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from pydantic import ValidationError

from app.domain.models import Sample
from app.io.fasta_import import parse_fasta, generate_sample_id
from app.services.lab_service import LabService

FASTA_EXTENSIONS = {".fasta", ".fa"}


@dataclass
class ImportReport:
    imported: list[tuple[str, str]] = field(default_factory=list)       # (header, sample_id)
    failed: list[tuple[str, str, str]] = field(default_factory=list)    # (header, file name, error)
    empty_files: list[str] = field(default_factory=list)                # file names without records
    files_found: int = 0


def import_fasta_directory(
    service: LabService,
    import_dir: Path,
    processed_dir: Path,
    save: Callable[[], None],
) -> ImportReport:
    """
    Register every record of every FASTA file in `import_dir` as a new sample
    with a random unique ID. `save` is called after each file, before that file
    is moved (timestamped) into `processed_dir`. Files without records stay put.
    """
    import_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    report = ImportReport()
    files = sorted(
        p for p in import_dir.iterdir()
        if p.is_file() and p.suffix.lower() in FASTA_EXTENSIONS
    )
    report.files_found = len(files)
    existing_ids = set(service.get_state().keys())

    for file_path in files:
        records = parse_fasta(file_path.read_text(encoding="utf-8"))
        if not records:
            report.empty_files.append(file_path.name)
            continue

        for header, sequence in records:
            try:
                sample_id = generate_sample_id(existing_ids)
                service.add_sample(Sample(sample_id=sample_id, sample_dna=sequence))
                existing_ids.add(sample_id)
                report.imported.append((header, sample_id))
            except (ValidationError, ValueError) as e:
                report.failed.append((header, file_path.name, str(e)))

        save()
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        file_path.rename(processed_dir / f"{timestamp}_{file_path.name}")

    return report
