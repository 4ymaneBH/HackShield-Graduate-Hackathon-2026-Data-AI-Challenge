"""Arbitration tests build independent observations and replay serialized snapshots."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from vericlaim.assessment import FORM, POLICY, assess
from vericlaim.decision import arbitrate, render_letter, validate_decision


CONTRACT = (Path(__file__).parents[1] / "data/synthetic-dataset/contracts/auto-policy-synthetic.md").read_text(encoding="utf-8")
VALUES = {
    "incident_type": "collision", "description": "Left side impact", "incident_date": "2026-11-17",
    "declared_amount_eur": 1850, "quote_amount_eur": 1850, "quote_date": "2026-11-18",
    "repair_zone": "aile avant gauche", "deductible_eur": 300, "coverage": ["collision_damage"],
    "effective_from": "2026-01-01", "effective_to": "2026-12-31",
}


def observe(key, value):
    source = "form" if key in FORM else "contract" if key in POLICY else "pdf"
    return {"evidence_id": f"ev-{key.replace('_', '-')}", "claim": f"{key} = {value}",
            "source_type": source, "source_ref": f"example-{source}#{key}",
            "confidence": 1, "attributes": {key: value}}


def snapshot(contract=CONTRACT, **changes):
    facts = {**VALUES, **changes}
    return assess({"claim_id": "TEST-ARBITRATION", "evidences": [
        observe(key, value) for key, value in facts.items() if value is not None]}, contract)


def test_snapshot_replay_uses_no_source_files(tmp_path, monkeypatch):
    store = snapshot()
    expected = arbitrate(store)
    monkeypatch.chdir(tmp_path)
    assert arbitrate(json.loads(json.dumps(store))) == expected
    assert expected["eligible_amount_eur"] == 1550
    assert {"C-01", "C-05"} <= set(expected["citations"])
    assert "EUR 1550" in render_letter(expected)


def test_low_risk_uses_the_compared_facts_and_excludes_the_missing_evidence_clause():
    decision = arbitrate(snapshot())
    assertion = next(a for a in decision["assertions"] if a["kind"] == "fraud_risk")
    assert {"ev-incident-date", "ev-quote-date", "ev-quote-amount-eur"} <= set(assertion["citations"])
    assert {"ev-clause-c-03", "C-03"}.isdisjoint(assertion["citations"])


@pytest.mark.parametrize("corruption", ["invented", "irrelevant", "missing", "wrong_payout", "unbacked_letter"])
def test_independent_validation_rejects_altered_decision(corruption):
    store = snapshot()
    decision = arbitrate(store)
    if corruption == "invented":
        decision["citations"].append("ev-never-seen")
    if corruption == "irrelevant":
        assertion = next(a for a in decision["assertions"] if a["kind"] == "deductible_eur")
        assertion["citations"] = ["ev-incident-date"]
    if corruption == "missing":
        decision["citations"].remove("C-05")
    if corruption == "wrong_payout":
        decision["eligible_amount_eur"] = 5
    if corruption == "unbacked_letter":
        decision["explanation"] += " Additional EUR 200 granted."
    with pytest.raises(ValueError):
        validate_decision(decision, store)


def test_dual_conflict_records_both_sides_and_no_payout():
    store = snapshot(declared_amount_eur=9800, incident_date="2026-11-25")
    decision = arbitrate(store)
    assert (decision["route"], decision["fraud_risk"], decision["eligible_amount_eur"]) == ("fraud_review", "high", None)
    findings = {f["kind"]: f for f in store["consistency"]["findings"]}
    assert findings["amount_difference"]["value"] == 7950
    assert findings["amount_difference"]["citations"] == ["ev-declared-amount-eur", "ev-quote-amount-eur"]
    assert findings["preceding_quote"]["value"] == 7
    assert findings["preceding_quote"]["citations"] == ["ev-incident-date", "ev-quote-date"]
    assert {"C-01", "C-04"} <= set(decision["citations"])
    assert "earlier quote" in decision["review_action"]


def test_irrelevant_quote_is_visible_on_excluded_loss():
    store = snapshot(declared_amount_eur=3100, incident_date="2026-11-28", incident_type="mechanical_failure",
                     description="Engine failure without a collision.", coverage=["third_party_liability"])
    decision = arbitrate(store)
    assert (decision["decision"], decision["route"], decision["fraud_risk"]) == ("not_covered", "automatic", "low")
    assert all(f["weight"] == 0 for f in store["consistency"]["findings"])
    assert "limited_quote_relevance" in {a["kind"] for a in decision["assertions"]}
    assert "C-02" in decision["citations"]


@pytest.mark.parametrize("changes", [
    {"quote_amount_eur": None, "evidence_gap": "Repair estimate unreadable"},
    {"effective_from": None},
    {"coverage": ["unknown_endorsement"]},
    {"description": "Right rear panel damaged"},
    {"incident_type": "mechanical_failure", "description": "Collision caused an engine failure"},
])
def test_incomplete_or_ambiguous_claim_goes_to_human(changes):
    decision = arbitrate(snapshot(**changes))
    assert decision["route"] == "human_review"
    assert decision["eligible_amount_eur"] is None
    assert decision["review_action"]


def test_changed_contract_cannot_use_old_rule_with_same_identifier():
    decision = arbitrate(snapshot(contract=CONTRACT.replace("Collision damage is covered", "Collision damage is excluded")))
    assert decision["route"] == "human_review"
    assert decision["eligible_amount_eur"] is None


def test_changed_assessment_cannot_force_autopayment():
    store = snapshot(quote_date="2026-10-01")
    modified = deepcopy(store)
    modified["fraud"] = snapshot()["fraud"]
    with pytest.raises(ValueError, match="assessment"):
        arbitrate(modified)


@pytest.mark.parametrize("deductible,expected", [(0, 1800.24), (1700.19, 100.05), (2000, 0)])
def test_payment_uses_exact_decimal_and_zero_floor(deductible, expected):
    decision = arbitrate(snapshot(declared_amount_eur=1800.24, quote_amount_eur=1800.24, deductible_eur=deductible))
    assert decision["eligible_amount_eur"] == expected
