"""Run the same repository CLI as a judge, using isolated copies of the public data."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "data" / "synthetic-dataset"
LABELS = json.loads((PUBLIC / "expected-results.json").read_text())
SCHEMA = json.loads((ROOT / "contracts/evidence-store.schema.json").read_text())


def cli(*args):
    process = subprocess.run(
        [sys.executable, "-m", "vericlaim", *map(str, args)], cwd=ROOT,
        text=True, encoding="utf-8", capture_output=True, timeout=60,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert process.returncode == 0, (args, process.stderr, process.stdout)
    return json.loads(process.stdout)


@pytest.fixture
def pack(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(ROOT / "data/sample-claim", data / "sample-claim")
    shutil.copytree(PUBLIC, data / "synthetic-dataset", ignore=shutil.ignore_patterns("expected-results.json"))
    return data / "synthetic-dataset/claims.json"


def run(pack, case=1):
    return cli("run", pack, "--case", f"CLM-SYN-{case:03}")


def evidence(bundle, key):
    return [ev for ev in bundle["evidence_store"]["evidences"] if key in ev["attributes"]]


def cited_fact(bundle, key, value):
    return next(ev for ev in evidence(bundle, key)
                if ev["attributes"][key] == value and ev["evidence_id"] in bundle["decision"]["citations"])


@pytest.mark.parametrize("label", LABELS, ids=[row["claim_id"] for row in LABELS])
def test_official_result(pack, label):
    result = cli("run", pack, "--case", label["claim_id"])
    Draft202012Validator(SCHEMA).validate(result["evidence_store"])
    decision = result["decision"]
    assert decision["claim_id"] == label["claim_id"]
    assert decision["decision"] == label["coverage_decision"]
    assert decision["route"] == label["route"]
    assert decision["fraud_risk"] == label["fraud_risk"]
    assert set(label["required_citations"]) <= set(decision["citations"])
    assert decision["needs_human_review"] == (label["route"] != "automatic")
    assert decision["explanation"] and result["letter"].strip()
    if label["claim_id"].endswith("001"):
        assert decision["eligible_amount_eur"] == 1550
        assert cited_fact(result, "quote_amount_eur", 1850)["source_type"] == "pdf"
        assert "policies.json" in cited_fact(result, "deductible_eur", 300)["source_ref"]
    elif label["claim_id"].endswith("002"):
        assert evidence(result, "declared_amount_eur")[0]["attributes"]["declared_amount_eur"] == 4200
        assert evidence(result, "evidence_gap")
        assert re.search("estimate|devis|repair", result["letter"], re.I)
    elif label["claim_id"].endswith("003"):
        for key, value in [("incident_date", "2026-11-25"), ("quote_date", "2026-11-18"),
                           ("quote_amount_eur", 1850), ("declared_amount_eur", 9800)]:
            cited_fact(result, key, value)
    else:
        cited_fact(result, "incident_type", "mechanical_failure")
        assert any(ev["evidence_id"] in decision["citations"] for ev in evidence(result, "coverage"))


def test_real_pdf_replaces_text_document(pack):
    data = pack.parent.parent
    estimate = data / "sample-claim" / "repair-estimate.txt"
    estimate.unlink()
    shutil.copyfile(ROOT / "tests/fixtures/repair-estimate.pdf", estimate.with_suffix(".pdf"))
    claims = json.loads(pack.read_text())
    claims[0]["attachments"][-1] = "../sample-claim/repair-estimate.pdf"
    pack.write_text(json.dumps(claims), encoding="utf-8")
    result = run(pack)
    quote = cited_fact(result, "quote_amount_eur", 1850)
    assert "repair-estimate.pdf" in quote["source_ref"]
    assert re.search(r"page\D*1\b", quote["source_ref"], re.I)
    cited_fact(result, "deductible_eur", 300)
    assert result["decision"]["eligible_amount_eur"] == 1550
    assert evidence(result, "quote_date")[0]["attributes"]["quote_date"] == "2026-11-18"
    assert "avant gauche" in evidence(result, "repair_zone")[0]["attributes"]["repair_zone"].lower()


def test_degraded_document_retains_form_and_refers(pack):
    (pack.parent.parent / "sample-claim/repair-estimate.txt").write_bytes(b"\xff\xfe\x00")
    result = run(pack)
    assert result["decision"]["route"] == "human_review"
    assert result["decision"]["eligible_amount_eur"] is None
    assert result["decision"]["fraud_risk"] == "unknown"
    assert evidence(result, "declared_amount_eur")[0]["attributes"]["declared_amount_eur"] == 1850
    assert not evidence(result, "quote_amount_eur")
    assert evidence(result, "evidence_gap")
    assert re.search("low_quality|extraction_failed", json.dumps(result["events"]))
    assert re.search("estimate|repair|devis", result["letter"], re.I)


def test_changed_policy_updates_amount_and_letter(pack):
    path = pack.with_name("policies.json")
    policies = json.loads(path.read_text())
    policies[0]["deductible_eur"] = 500
    path.write_text(json.dumps(policies), encoding="utf-8")
    result = run(pack)
    assert result["decision"]["decision"] == "covered"
    assert result["decision"]["route"] == "automatic"
    assert result["decision"]["eligible_amount_eur"] == 1350
    assert "policies.json" in cited_fact(result, "deductible_eur", 500)["source_ref"]
    cited_fact(result, "quote_amount_eur", 1850)
    assert re.search(r"1[,\s\u202f]?350", result["letter"])


def test_missing_optional_image_preserves_document_evidence(pack):
    (pack.parent.parent / "sample-claim/damage-left-side.svg").unlink()
    result = run(pack)
    assert any(e["stage"] == "image" and e["state"] in ("low_quality", "extraction_failed") for e in result["events"])
    assert all(ev["source_type"] != "image" for ev in result["evidence_store"]["evidences"]
               if "evidence_gap" not in ev["attributes"])
    assert evidence(result, "quote_amount_eur")[0]["attributes"]["quote_amount_eur"] == 1850
    assert evidence(result, "declared_amount_eur")[0]["attributes"]["declared_amount_eur"] == 1850


def test_sample_with_embedded_policy(pack):
    result = cli("run", pack.parent.parent / "sample-claim/claim.json")
    assert result["decision"]["claim_id"] == "CLM-DEMO-001"
    assert result["decision"]["explanation"] and result["letter"].strip()
    assert evidence(result, "quote_amount_eur")[0]["attributes"]["quote_amount_eur"] == 1850
    assert not evidence(result, "effective_from")
    assert not evidence(result, "effective_to")
    Draft202012Validator(SCHEMA).validate(result["evidence_store"])


def test_replay_without_raw_claim_or_policy(pack, tmp_path):
    result = run(pack)
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps(result["evidence_store"]), encoding="utf-8")
    pack.parent.parent.rename(tmp_path / "offline-data")
    replay = cli("replay", snapshot)
    replayed_decision = replay["decision"] if isinstance(replay.get("decision"), dict) else replay
    assert replayed_decision == result["decision"]
