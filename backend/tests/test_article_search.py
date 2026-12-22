"""Unit tests for the pure matching helpers behind catalog suggestions."""
import pytest

from app.services.article_search import _one_typo, _word_matches, _words_match, extract_specs


@pytest.mark.parametrize(
    ("text", "specs"),
    [
        ("Docking station USB-C, dual 4K", {"usbc", "4k"}),
        ("USB C dock", set()),  # unhyphenated forms are not recognised; embeddings cover them
        ('Business laptop 14" i5 / 16 GB / 512 GB SSD', {"14in", "i5", "16gb", "512gb"}),
        ("14-inch notebook i5 16GB 1 TB", {"14in", "i5", "16gb", "1tb"}),
        ("Charging cable J1772, 11.5 kW, 16 ft", {"11.5kw", "16ft"}),
        ("Docking station USB-C, 90 W PD", {"usbc", "90w"}),
        ("Docking station Thunderbolt 4", {"thunderbolt4"}),
        ("dock", set()),
    ],
)
def test_extract_specs(text, specs):
    assert extract_specs(text) == specs


def test_more_specific_queries_only_narrow():
    candidate = extract_specs('Business laptop 14" i7 / 32 GB / 1 TB SSD')
    assert extract_specs("laptop 14 inch i7") <= candidate
    assert not extract_specs("laptop i5 16 GB") <= candidate


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("dokcing", "docking", True),  # transposition
        ("docking", "dockng", True),  # deletion
        ("docking", "dockingg", True),  # insertion
        ("docking", "dacking", True),  # substitution
        ("docking", "docking", True),
        ("docking", "dkcoing", False),  # two edits
        ("dock", "docking", False),
    ],
)
def test_one_typo(a, b, expected):
    assert _one_typo(a, b) is expected


def test_words_match_prefixes_typos_and_all_words_required():
    description = "Docking station USB-C, dual 4K"
    assert _word_matches("doc", "docking")  # partial typing
    assert not _word_matches("dokc", "docking")  # short words get no typo tolerance
    assert _word_matches("dokcing", "docking")
    assert _words_match(["dual", "4k", "dock"], description)  # any order
    assert _words_match(["dokcing", "station"], description)
    assert not _words_match(["dock", "monitor"], description)
    assert not _words_match([], description)
