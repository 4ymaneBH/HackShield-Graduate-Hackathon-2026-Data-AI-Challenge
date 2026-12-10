from pathlib import Path

import pytest

from vericlaim.repair_document import read_estimate_fields


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("estimate", "expected_page", "expected_zone"),
    [
        ("tests/fixtures/repair-estimate.pdf", 1, "aile avant gauche et portière avant gauche"),
        ("data/sample-claim/repair-estimate.txt", None, "aile avant gauche et portiere avant gauche"),
    ],
)
def test_extracts_labeled_quote_fields_with_source_locations(estimate, expected_page, expected_zone):
    fields = read_estimate_fields(ROOT / estimate)
    assert [(field.key, field.text) for field in sorted(fields, key=lambda field: field.key)] == [
        ("quote_amount_eur", "1850 EUR"),
        ("quote_date", "2026-11-18"),
        ("repair_zone", expected_zone),
    ]
    assert all(field.page == expected_page and field.line >= 1 for field in fields)
