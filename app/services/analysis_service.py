from dataclasses import dataclass
from typing import Callable

from app.analysis.dna_tools import reverse_complement, transcribe, translate
from app.domain.models import Sample


@dataclass(frozen=True)
class Analysis:
    key: str  # field name on Sample where the result is stored
    label: str
    func: Callable[[str], str]


ANALYSES = [
    Analysis("reverse_complement", "Reverse complement", reverse_complement),
    Analysis("rna_transcript", "Transcription (DNA to RNA)", transcribe),
    Analysis("protein", "Translation (RNA to protein)", translate),
]


def remaining_analyses(sample: Sample, skip: set[str] = frozenset()) -> list[Analysis]:
    """Analyses not yet stored on the sample, excluding any keys in `skip`."""
    return [a for a in ANALYSES if getattr(sample, a.key) is None and a.key not in skip]


def run_analysis(sample: Sample, analysis: Analysis) -> str:
    """Compute the analysis, store the result on the sample and return it. Raises ValueError on failure."""
    result = analysis.func(sample.sample_dna)
    setattr(sample, analysis.key, result)
    return result
