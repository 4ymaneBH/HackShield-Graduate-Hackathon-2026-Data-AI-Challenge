import json
import shutil
from pathlib import Path

import pytest

from vericlaim.extract import extract
from vericlaim.intake import load_claim


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def indexed(result):
    return {key: ev for ev in result["evidences"] for key in ev["attributes"] if key != "evidence_gap"}


def case_from_copy(tmp_path, change):
    pack = tmp_path / "pack"
    pack.mkdir()
    shutil.copy(DATA / "synthetic-dataset" / "policies.json", pack)
    raw = json.loads((DATA / "synthetic-dataset" / "claims.json").read_text(encoding="utf-8"))
    change(raw[0])
    path = pack / "cases.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return load_claim(path, raw[0]["claim_id"])


def test_official_cases_keep_separate_sources_and_case_local_pointers():
    path = DATA / "synthetic-dataset" / "claims.json"
    normal = indexed(extract(load_claim(path, "CLM-SYN-001")))
    assert normal["declared_amount_eur"]["source_ref"] == "claims.json#/0/estimated_amount_eur"
    assert normal["quote_amount_eur"]["source_ref"] == "../sample-claim/repair-estimate.txt#line=5"
    assert normal["quote_amount_eur"]["attributes"] == {"quote_amount_eur": 1850}
    assert normal["deductible_eur"]["source_ref"] == "policies.json#/0/deductible_eur"
    assert normal["deductible_eur"]["attributes"] == {"deductible_eur": 300}
    incomplete = extract(load_claim(path, "CLM-SYN-002"))
    assert indexed(incomplete)["declared_amount_eur"]["attributes"] == {"declared_amount_eur": 4200}
    gap, = [ev for ev in incomplete["evidences"] if "evidence_gap" in ev["attributes"]]
    assert gap["source_ref"] == "claims.json#/1/attachments"
    assert "repair estimate" in gap["claim"]


def test_standalone_normalizes_french_and_cites_missing_policy_dates():
    result = extract(load_claim(DATA / "sample-claim" / "claim.json"))
    facts = indexed(result)
    assert facts["coverage"]["attributes"] == {"coverage": ["collision_damage"]}
    assert facts["incident_type"]["attributes"] == {"incident_type": "collision"}
    assert facts["incident_type"]["source_ref"] == "claim.json#/incident/description"
    assert facts["declared_amount_eur"]["source_ref"] == "claim.json#/incident/estimated_amount_eur"
    gaps = [ev for ev in result["evidences"] if "evidence_gap" in ev["attributes"]]
    assert len(gaps) == 2
    assert all(ev["source_ref"] == "claim.json#/policy" for ev in gaps)
    assert not any(ev["source_type"] == "image" for ev in result["evidences"])


def test_real_pdf_in_substituted_case_with_windows_relative_path(tmp_path):
    claim = case_from_copy(tmp_path, lambda case: case.update(attachments=[r"inputs\replacement.pdf"]))
    path = Path(claim["attachments"][0]["path"])
    path.parent.mkdir()
    shutil.copy(ROOT / "tests" / "fixtures" / "repair-estimate.pdf", path)
    facts = indexed(extract(claim))
    for key, value in (("repair_zone", "aile avant gauche et portière avant gauche"),
                       ("quote_date", "2026-11-18"), ("quote_amount_eur", 1850)):
        assert facts[key]["attributes"] == {key: value}
        assert facts[key]["source_ref"].startswith("inputs/replacement.pdf#page=1&line=")


@pytest.mark.parametrize("content", [None, b"\xff\x00", b"no labeled fields"])
def test_unavailable_or_unusable_estimate_preserves_form(tmp_path, content):
    claim = case_from_copy(tmp_path, lambda case: case.update(attachments=["estimate.txt"]))
    if content is not None:
        Path(claim["attachments"][0]["path"]).write_bytes(content)
    result = extract(claim)
    assert any(event["state"] == "low_quality" for event in result["events"])
    facts = indexed(result)
    assert "quote_amount_eur" not in facts
    assert facts["declared_amount_eur"]["attributes"] == {"declared_amount_eur": 1850}
    gap, = [ev for ev in result["evidences"] if "evidence_gap" in ev["attributes"]]
    assert gap["source_ref"] == "cases.json#/0/attachments/0"


@pytest.mark.parametrize("total", ["1 850,35 €", "1,850.35 EUR", "1.850,35 EUR"])
def test_amount_precision_and_partial_extraction(tmp_path, total):
    claim = case_from_copy(tmp_path, lambda case: case.update(attachments=["estimate.txt"]))
    Path(claim["attachments"][0]["path"]).write_text(
        f"Montant total TTC: {total}\nDate du devis: 18/11/2026\n", encoding="utf-8")
    result = extract(claim)
    facts = indexed(result)
    assert facts["quote_amount_eur"]["attributes"] == {"quote_amount_eur": 1850.35}
    assert facts["quote_date"]["attributes"] == {"quote_date": "2026-11-18"}
    assert any("repair_zone" in ev["reason"] and ev["state"] == "extraction_failed" for ev in result["events"])


@pytest.mark.parametrize("change", [
    {"domain": "health"}, {"incident": {"date": "2026-02-30"}}, {"estimated_amount_eur": True},
    {"estimated_amount_eur": -1}, {"policy_id": "absent"}, {"attachments": ["../../outside.txt"]},
    {"attachments": [r"C:\outside.txt"]}, {"attachments": ["/outside.txt"]},
])
def test_invalid_input_is_distinct_from_missing_evidence(tmp_path, change):
    with pytest.raises(ValueError):
        case_from_copy(tmp_path, lambda case: case.update(change))
