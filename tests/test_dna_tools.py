import pytest

from app.analysis.dna_tools import (
    reverse_complement, transcribe, translate, find_fragment_positions, extract_region_after,
)


@pytest.mark.parametrize("dna, expected", [
    ("AACG", "CGTT"),
    ("ACGTN-RY", "RY-NACGT"),  # IUPAC ambiguity codes and gaps
])
def test_reverse_complement(dna, expected):
    assert reverse_complement(dna) == expected


def test_transcribe_replaces_t_with_u():
    assert transcribe("ATTGCT") == "AUUGCU"


@pytest.mark.parametrize("dna, expected", [
    ("ATGAAATAA", "MK"),       # stops at stop codon
    ("ATGAAATAAGGG", "MK"),    # ignores bases after stop codon
    ("GGGATGAAACCC", "MKP"),   # finds a later start codon, no stop codon needed
    ("ATGAAAG", "MK"),         # ignores an incomplete trailing codon
])
def test_translate(dna, expected):
    assert translate(dna) == expected


def test_translate_without_start_codon_raises():
    with pytest.raises(ValueError, match="does not contain a gene"):
        translate("CCCCCCCCCC")


@pytest.mark.parametrize("dna, pattern, expected", [
    ("ACGTACGT", "ACG", [0, 4]),
    ("AAAA", "AA", [0, 1, 2]),  # overlapping matches
    ("ACGT", "TTT", []),
    ("ACGT", "", []),
])
def test_find_fragment_positions(dna, pattern, expected):
    assert find_fragment_positions(dna, pattern) == expected


@pytest.mark.parametrize("dna, recognition, length, expected", [
    ("AAACGTTTGG", "CGT", 3, "TTG"),
    ("CGTAACGTGG", "CGT", 2, "AA"),  # uses first match
    ("AAAAAA", "CGT", 2, None),      # recognition missing
    ("AACGTT", "CGT", 3, None),      # too few bases after match
])
def test_extract_region_after(dna, recognition, length, expected):
    assert extract_region_after(dna, recognition, length) == expected
