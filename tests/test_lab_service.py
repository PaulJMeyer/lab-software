import pytest

from app.domain.models import Sample, FragmentTemplate
from app.services.lab_service import LabService
from app.services.template_service import TemplateService


@pytest.fixture
def service():
    s = LabService()
    s.add_sample(Sample(sample_id="111111111", sample_dna="ACGT"))
    return s


def test_add_and_list(service):
    service.add_sample(Sample(sample_id="222222222", sample_dna="TTTT"))
    assert [s.sample_id for s in service.list_samples()] == ["111111111", "222222222"]


def test_duplicate_id_is_rejected(service):
    with pytest.raises(ValueError, match="already exists"):
        service.add_sample(Sample(sample_id="111111111", sample_dna="GGGG"))


def test_update_replaces_dna_clears_results_keeps_metadata(service):
    service.find_sample("111111111").protein = "M"
    service.find_sample("111111111").gene_symbol = "BRCA1"
    updated = service.update_sample("111111111", "TTTT")
    assert updated.sample_dna == "TTTT"
    assert updated.protein is None
    assert updated.gene_symbol == "BRCA1"  # source metadata is kept


def test_delete(service):
    service.delete_sample("111111111")
    assert service.find_sample("111111111") is None


@pytest.mark.parametrize("action", [
    lambda s: s.update_sample("999999999", "ACGT"),
    lambda s: s.delete_sample("999999999"),
])
def test_unknown_id_is_rejected(service, action):
    with pytest.raises(ValueError, match="not found"):
        action(service)


def test_template_service_rejects_duplicate_names():
    service = TemplateService()
    template = FragmentTemplate(name="Gene X", recognition_sequence="ACGT", wildtype_sequence="TT")
    service.add_template(template)
    assert service.find_template("Gene X") == template
    with pytest.raises(ValueError, match="already exists"):
        service.add_template(template)
