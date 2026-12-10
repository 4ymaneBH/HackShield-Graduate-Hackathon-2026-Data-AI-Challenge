"""Run from the repository root with python -m evals.run [--output FILE]."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import platform
import random
import re
import statistics
from tempfile import TemporaryDirectory
from time import perf_counter

from jsonschema import Draft202012Validator

from .fixtures import PUBLIC, ROOT, SUITE, load, materialize
from vericlaim.pipeline import run_claim


ROUTES = ("automatic", "human_review", "fraud_review")
AUDIT_SEED = 2026
SCHEMA = Draft202012Validator(load(ROOT / "contracts/evidence-store.schema.json"))


def ratio(count, denominator):
    return {"count": count, "denominator": denominator,
            "rate": round(count / denominator, 6) if denominator else None}


def elapsed_summary(values):
    return {"n": len(values), "mean_ms": round(statistics.mean(values), 3),
            "p95_nearest_rank_ms": round(sorted(values)[math.ceil(0.95 * len(values)) - 1], 3)}


def engine_hash():
    """Fingerprint implementation and contract without requiring a Git checkout."""
    digest = sha256()
    for path in [*sorted((ROOT / "vericlaim").glob("*.py")), ROOT / "contracts/evidence-store.schema.json",
                 PUBLIC / "contracts/auto-policy-synthetic.md"]:
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\x00")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\x00")
    return digest.hexdigest()


def cite_index(store):
    return {ref: obs for obs in store["evidences"]
            for ref in (obs["evidence_id"], obs.get("attributes", {}).get("clause_id")) if ref}


def raw_excerpt(pack_dir, source_ref):
    """Read the source location independently of the extraction and arbitration code."""
    filename, _, location = source_ref.partition("#")
    path = pack_dir / filename
    if path.suffix == ".json":
        value = load(path)
        for key in location.split("/")[1:]:
            value = value[int(key)] if isinstance(value, list) else value[key]
        return value
    lines = path.read_text(encoding="utf-8").splitlines()
    if path.suffix == ".txt":
        return lines[int(location.removeprefix("line="))-1]
    if path.suffix == ".md":
        headings = [i for i, line in enumerate(lines) if line.startswith("## ")]
        for i, start in enumerate(headings):
            if re.search(r"\b" + re.escape(location) + r"\b", lines[start]):
                end = headings[i+1] if i+1 < len(headings) else len(lines)
                return "\n".join(lines[start:end]).strip()
    raise ValueError(f"Unrecognized source reference {source_ref}")


def measure(path, labels, fields=None):
    rows, bundles, latencies = [], {}, []
    schema_issues, field_scores, score_dist = {}, defaultdict(list), defaultdict(list)
    attempts, failures, bad_fields, unexpected_fields, thresholds = Counter(), Counter(), [], [], set()
    rejected, regenerated, resolutions, invalid_decisions = 0, 0, [], 0
    for cid, expected in labels.items():
        start = perf_counter()
        try:
            bundle = run_claim(path, claim_id=cid)
        except Exception as error:
            latencies.append((perf_counter() - start) * 1000)
            rows.append({"id": cid, "expected": expected, "error": type(error).__name__ + ": " + str(error)})
            for field in (fields or {}).get(cid, {}):
                field_scores[field].append(False)
            continue
        latencies.append((perf_counter() - start) * 1000)
        bundles[cid] = bundle
        dec, store = bundle["decision"], bundle["evidence_store"]
        problems = [err.message for err in SCHEMA.iter_errors(store)]
        if problems:
            schema_issues[cid] = problems
        cited = dec["citations"]
        existing = cite_index(store)
        resolutions.extend(ref in existing for ref in cited)
        invalid_decisions += int(not cited or any(ref not in existing for ref in cited))
        threshold = store["fraud"].get("threshold")
        if threshold is not None:
            thresholds.add(threshold)
        if dec["fraud_risk"] != "unknown":
            score_dist[dec["fraud_risk"]].append(dec["fraud_score"])
        if fields:
            observed = defaultdict(list)
            for ev in store["evidences"]:
                for key, value in ev["attributes"].items():
                    observed[key].append(value)
            for key, truth in fields[cid].items():
                correct = observed[key] == [truth]
                field_scores[key].append(correct)
                if not correct:
                    bad_fields.append([cid, key, truth, observed[key]])
            for key in {"repair_zone", "quote_date", "quote_amount_eur"} - fields[cid].keys():
                if observed[key]:
                    unexpected_fields.append([cid, key, observed[key]])
        events = bundle["events"]
        # One exposure per case and stage, including top-level timed stages and optional attachment stages.
        def stage_name(name):
            return "arbitration" if name == "arbiter" else name
        stages = {stage_name(e["stage"]) for e in events} | set(bundle["timings_ms"])
        stages.discard("total")
        attempts.update(stages)
        failures.update({stage_name(e["stage"]) for e in events if e.get("state") in {
            "invalid_input", "extraction_failed", "low_quality", "citation_invalid"}})
        rejected += sum(e.get("state") == "citation_invalid" for e in events)
        regenerated += sum(e.get("state") == "regenerated" for e in events)
        row = {"id": cid, "expected": expected, "coverage": dec["decision"], "route": dec["route"],
               "risk": dec["fraud_risk"], "eligible_eur": dec["eligible_amount_eur"]}
        if "required_clauses" in expected:
            row["required_clauses_present"] = set(expected["required_clauses"]) <= set(cited)
        if any(e["state"] in ("low_quality", "extraction_failed") for e in events):
            row["degraded_input"] = {"events": [e for e in events if e["state"] in ("low_quality", "extraction_failed")],
                                     "retained_observation_keys": sorted({k for ev in store["evidences"]
                                         for k in ev["attributes"] if k not in ("passage", "heading", "clause_id", "evidence_gap")}),
                                     "requested_action": dec["review_action"]}
        rows.append(row)

    n = len(rows)
    def count(predicate):
        return sum(bool(predicate(r)) for r in rows)

    def correct(r):
        expected = r["expected"]
        return (r.get("coverage") == expected["coverage"] and r.get("route") == expected["route"] and
                (expected["coverage"] != "covered" or r.get("eligible_eur") == expected["eligible_eur"]))

    predicted = Counter(r.get("route", "pipeline_error") for r in rows)
    matrix = {route: {dest: count(lambda r: r["expected"]["route"] == route and r.get("route", "pipeline_error") == dest)
                      for dest in (*ROUTES, "pipeline_error")} for route in ROUTES}
    true_positive = matrix["fraud_review"]["fraud_review"]
    expected_fraud = sum(matrix["fraud_review"].values())
    predicted_fraud = predicted["fraud_review"]
    known = sum(len(scores) for scores in score_dist.values())
    scored_fields = [v for results in field_scores.values() for v in results]
    metrics = {
        "cases": n, "issued": len(bundles), "pipeline_exceptions": n-len(bundles),
        "coverage_accuracy": ratio(count(lambda r: r.get("coverage") == r["expected"]["coverage"]), n),
        "route_accuracy": ratio(count(lambda r: r.get("route") == r["expected"]["route"]), n),
        "risk_accuracy": ratio(count(lambda r: r.get("risk") == r["expected"]["risk"]), n),
        "decision_route_amount_correct": ratio(count(correct), n),
        "route_precision": {r: ratio(matrix[r][r], predicted[r]) for r in ROUTES},
        "automatic_handling": ratio(predicted["automatic"], n),
        "wrong_automatic_outcomes": ratio(count(lambda r: r.get("route") == "automatic" and not correct(r)), predicted["automatic"]),
        "review_rate": ratio(predicted["human_review"] + predicted_fraud, n),
        "ambiguous_reaching_review": ratio(count(lambda r: r["expected"]["route"] != "automatic" and
                                                 r.get("route") in ("human_review", "fraud_review")),
                                          count(lambda r: r["expected"]["route"] != "automatic")),
        "route_matrix_expected_rows_predicted_columns": matrix,
        "fraud_referral": {"precision": ratio(true_positive, predicted_fraud), "recall": ratio(true_positive, expected_fraud),
                           "f1": ratio(2 * true_positive, expected_fraud + predicted_fraud),
                           "false_positives": [r["id"] for r in rows if r.get("route") == "fraud_review" and r["expected"]["route"] != "fraud_review"],
                           "missed_referrals": [r["id"] for r in rows if r.get("route") != "fraud_review" and r["expected"]["route"] == "fraud_review"]},
        "fraud_thresholds": sorted(thresholds), "scores_by_known_predicted_risk": dict(score_dist),
        "unknown_scores_excluded": len(bundles)-known,
        "issued_with_absent_or_unresolved_citation": ratio(invalid_decisions, len(bundles)),
        "unique_citations_per_decision_resolved": ratio(sum(resolutions), len(resolutions)),
        "schema_failures": ratio(len(schema_issues), len(bundles)), "schema_issues": schema_issues,
        "citation_invalid_events": rejected, "regenerated_events": regenerated,
        "stage_claim_failures_over_exposures": {stage: ratio(failures[stage], attempts[stage]) for stage in sorted(attempts)},
        "latency": elapsed_summary(latencies), "cases_detail": rows,
    }
    if fields:
        metrics["extraction"] = {"exact": ratio(sum(scored_fields), len(scored_fields)),
                                 "by_field": {k: ratio(sum(v), len(v)) for k,v in field_scores.items()},
                                 "mismatches": bad_fields, "unexpected_document_fields": unexpected_fields}
    return metrics, bundles


def evaluate_public():
    public_labels = {r["claim_id"]: {"coverage": r["coverage_decision"], "route": r["route"],
                                     "risk": r["fraud_risk"], "eligible_eur": 1550 if r["coverage_decision"] == "covered" else None,
                                     "required_clauses": r["required_citations"]} for r in load(PUBLIC / "expected-results.json")}
    public, _ = measure(PUBLIC / "claims.json", public_labels)
    return public


def evaluate():
    public = evaluate_public()
    labels = {cid: {"coverage": coverage, "route": route, "risk": risk, "eligible_eur": eur}
              for cid, coverage, route, risk, eur in load(SUITE / "reserved/labels.json")}
    selected = random.Random(AUDIT_SEED).choice(sorted(labels))
    with TemporaryDirectory() as tmp:
        path, fields = materialize(Path(tmp) / "data" / "synthetic-dataset")
        held, bundles = measure(path, labels, fields)
        bundle = bundles.get(selected)
        audit = {"seed": AUDIT_SEED, "case": selected, "status": "pipeline_exception"}
        if bundle:
            decision = bundle["decision"]
            evidence = cite_index(bundle["evidence_store"])
            audit.update(status="awaiting_source_review", assertions=decision["assertions"],
                         sources={ref: evidence.get(ref) for ref in decision["citations"]})
            audit["raw_excerpts"] = {}
            for obs in audit["sources"].values():
                if obs is None:
                    continue
                ref = obs["source_ref"]
                try:
                    audit["raw_excerpts"][ref] = raw_excerpt(path.parent, ref)
                except (OSError, LookupError, UnicodeError, ValueError) as error:
                    audit["raw_excerpts"][ref] = {"unresolved_source": str(error)}
            digest = sha256(json.dumps(audit, sort_keys=True).encode()).hexdigest()
            audit["sha256"] = digest
            ledger = SUITE / "citation-audit.json"
            if ledger.exists() and load(ledger).get("sha256") == digest:
                audit.update(status="reviewed", review=load(ledger))
    return {"engine_sha256": engine_hash(), "public": public, "reserved": held, "source_audit": audit,
            "environment": {"python": platform.python_version(), "os": platform.system(), "machine": platform.machine()},
            "cost_per_claim": {"marginal_external_api_usd": 0, "basis": "Local file readers and deterministic rules. No metered requests. Compute, storage and operator time excluded."}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the report as UTF-8 JSON.")
    parser.add_argument("--public-only", action="store_true", help="Run only official examples during development.")
    args = parser.parse_args()
    report = {"engine_sha256": engine_hash(), "public": evaluate_public()} if args.public_only else evaluate()
    data = json.dumps(report, indent=2, ensure_ascii=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(data + "\n", encoding="utf-8")
        print(args.output)
    else:
        print(data)


if __name__ == "__main__":
    main()
