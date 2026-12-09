import pytest

from app.domain.models import Sample
from app.services.analysis_service import ANALYSES, remaining_analyses, run_analysis


def test_run_analysis_stores_result_and_shrinks_remaining():
    sample = Sample(sample_id="111111111", sample_dna="ATGAAATAA")
    reverse_complement = ANALYSES[0]
    assert run_analysis(sample, reverse_complement) == "TTATTTCAT"
    assert sample.reverse_complement == "TTATTTCAT"
    assert reverse_complement not in remaining_analyses(sample)


def test_failed_analysis_stores_nothing_and_can_be_skipped():
    sample = Sample(sample_id="111111111", sample_dna="CCCC")
    translation = next(a for a in ANALYSES if a.key == "protein")
    with pytest.raises(ValueError):
        run_analysis(sample, translation)
    assert sample.protein is None
    assert translation not in remaining_analyses(sample, skip={"protein"})
