import pytest
from pydantic import ValidationError

from app.domain.models import Sample, FragmentTemplate


def test_valid_sample_is_normalized_to_uppercase():
    sample = Sample(sample_id="123456789", sample_dna="acgtn-ry")
    assert sample.sample_dna == "ACGTN-RY"


@pytest.mark.parametrize("sample_id", ["", "12345678", "1234567890", "123456780", "12345678A"])
def test_invalid_sample_id_is_rejected(sample_id):
    with pytest.raises(ValidationError):
        Sample(sample_id=sample_id, sample_dna="ACGT")


@pytest.mark.parametrize("dna", ["", "ACGX", "ACG T"])
def test_invalid_dna_is_rejected(dna):
    with pytest.raises(ValidationError):
        Sample(sample_id="123456789", sample_dna=dna)


def test_template_is_normalized():
    t = FragmentTemplate(name="  Gene X ", recognition_sequence="acgt", wildtype_sequence="tt")
    assert (t.name, t.recognition_sequence, t.wildtype_sequence) == ("Gene X", "ACGT", "TT")


@pytest.mark.parametrize("fields", [
    {"name": "   ", "recognition_sequence": "ACGT", "wildtype_sequence": "TT"},
    {"name": "Gene X", "recognition_sequence": "ACGZ", "wildtype_sequence": "TT"},
    {"name": "Gene X", "recognition_sequence": "ACGT", "wildtype_sequence": ""},
])
def test_invalid_template_is_rejected(fields):
    with pytest.raises(ValidationError):
        FragmentTemplate(**fields)
