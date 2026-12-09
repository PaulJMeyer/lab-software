import pytest

from app.domain.models import FragmentTemplate
from app.services.fragment_service import check_template

TEMPLATE = FragmentTemplate(name="Gene X", recognition_sequence="ACGT", wildtype_sequence="TTT")


@pytest.mark.parametrize("dna, region, is_wildtype", [
    ("GGACGTTTTGG", "TTT", True),
    ("GGACGTTATGG", "TAT", False),
])
def test_check_template_detects_wildtype_and_mutant(dna, region, is_wildtype):
    match = check_template(dna, TEMPLATE)
    assert (match.region, match.is_wildtype) == (region, is_wildtype)


def test_check_template_returns_none_without_recognition_site():
    assert check_template("GGGGGGGG", TEMPLATE) is None
