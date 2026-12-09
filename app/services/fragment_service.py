from dataclasses import dataclass

from app.analysis.dna_tools import extract_region_after
from app.domain.models import FragmentTemplate


@dataclass(frozen=True)
class TemplateMatch:
    region: str
    is_wildtype: bool


def check_template(sample_dna: str, template: FragmentTemplate) -> TemplateMatch | None:
    """
    Locate the template's recognition sequence in the sample and compare the
    region right after it with the wildtype sequence. Returns None if the
    recognition sequence is missing or too little sequence follows it.
    """
    region = extract_region_after(
        sample_dna, template.recognition_sequence, len(template.wildtype_sequence)
    )
    if region is None:
        return None
    return TemplateMatch(region=region, is_wildtype=region == template.wildtype_sequence)
