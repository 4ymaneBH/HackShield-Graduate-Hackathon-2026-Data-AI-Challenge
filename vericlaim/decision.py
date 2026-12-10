"""Blind deterministic arbitration and semantic verification against a frozen EvidenceStore."""

from copy import deepcopy

from .assessment import (DOCUMENT, REQUIRED, Facts, collision_coverage, incident_kind, matching_panel_photos,
                         json_money, mechanical_exclusion, summaries, without_collision)


def ordered(*groups):
    return list(dict.fromkeys(ref for group in groups for ref in group))


def assertion(kind, value, text, refs):
    return {"kind": kind, "value": value, "text": text, "citations": refs}


def review(facts, missing, explanation, action, refs=()):
    references = ordered(refs, facts.refs("evidence_gap", *missing), facts.supports("C-03"))
    if not references:
        # A snapshot can lack the evidence-requirement clause. Cite the submitted
        # claim as context and ask for review without asserting a contract right.
        references = facts.refs("incident_type", "description", "coverage")
    return ("undetermined", "human_review", explanation, action, references)


def resolve(facts, consistency, fraud):
    kind = incident_kind(facts)
    findings = consistency["findings"]
    missing = consistency["unresolved_fields"]
    core = facts.refs("incident_type", "description", "coverage")
    if mechanical_exclusion(facts) and facts.supports("C-02"):
        return ("not_covered", "automatic", "The reported mechanical failure occurred without a collision. The listed policy coverages provide no benefit for this loss under C-02.",
                "Record the exclusion and send the coverage explanation.", ordered(core, facts.supports("C-02")))
    signals = [item for f in findings if f["weight"] for item in f["citations"]]
    if fraud["risk"] == "high" and all(c in facts.clauses for c in ("C-01", "C-04")):
        action = []
        if any(f["kind"] == "amount_difference" and f["weight"] for f in findings):
            action.append("reconcile the declaration with an itemized repair estimate")
        if any(f["kind"] == "preceding_quote" and f["weight"] for f in findings):
            action.append("verify the incident date and whether the earlier quote belongs to this loss")
        return ("undetermined", "fraud_review", "The documented contradictions meet the referral threshold under C-04. Coverage under C-01 requires clarification.",
                "Ask the reviewer to " + " and ".join(action) + ".", ordered(core, signals, facts.supports("C-01", "C-04")))
    if kind != "collision" or without_collision(facts):
        return review(facts, missing, "The declared event does not establish an insured collision under the available provisions.",
                      "Confirm the incident circumstances and applicable coverage with the policyholder.", core)
    if fraud["risk"] == "high":
        return review(facts, missing, "The contradictions require review and the applicable contract wording needs verification.",
                      "Verify the collision and referral clauses and reconcile the conflicting evidence.", ordered(core, signals))
    if missing or facts.refs("evidence_gap"):
        gap_refs = facts.refs("evidence_gap")
        names = ", ".join(name.replace("_", " ") for name in missing)
        details = " Resolve these fields: " + names + "." if names else ""
        need_document = any(k in DOCUMENT for k in missing) or any(
            "estimate" in facts.ids[ref]["claim"].casefold() for ref in gap_refs)
        action = ("Request a legible, dated, itemized repair estimate with the repair location and total." if need_document
                  else "Obtain the missing information and verify it against the original form and policy.")
        return review(facts, missing, "The available evidence is insufficient for an automatic decision." + details,
                      action + details, core)
    if not all(c in facts.clauses for c in ("C-01", "C-05")):
        return review(facts, [], "The contract does not establish all provisions needed to settle this collision claim.",
                      "Verify the collision and deductible clauses in the applicable contract.", core)
    dates = facts.refs("incident_date", "effective_from", "effective_to")
    start, end, incident = (facts.value(k) for k in ("effective_from", "effective_to", "incident_date"))
    if start > end:
        return review(facts, [], "The policy effective dates are in reverse order.",
                      "Verify the effective dates in the signed policy.", dates)
    if not start <= incident <= end:
        return ("not_covered", "automatic", f"The reported collision on {incident} falls outside the policy period {start} through {end} specified by C-01.",
                "Provide the policy dates and coverage explanation to the claimant.", ordered(core, dates, facts.supports("C-01")))
    if not collision_coverage(facts):
        return review(facts, [], "The listed coverages do not establish collision protection for the claimed loss.",
                      "Confirm the scope of the policy and any endorsements.", core)
    if findings:
        if any(f["kind"] == "photo_discrepancy" for f in findings):
            return review(facts, [], "The matched panel view and the itemized repair evidence require clarification.",
                          "Request a closer photo of the quoted panel and ask the repairer to identify the work on it.",
                          ordered(core, *(f["citations"] for f in findings)))
        return review(facts, [], "The form and repair evidence need reconciliation before settlement.",
                      "Verify that the repair location and the quoted amount correspond to this incident.",
                      ordered(core, *(f["citations"] for f in findings)))
    matching = [row["evidence_id"] for row, obs in matching_panel_photos(facts) if obs["status"] == "damage_detected"]
    return ("covered", "automatic", "Collision damage is covered under C-01. The incident is within the policy dates and the repair evidence is consistent with the declaration.",
            "Send the settlement calculation to the claimant.", ordered(core, dates, facts.refs("repair_zone", "quote_date"), matching, facts.supports("C-01")))


def decision_from_facts(store):
    facts = Facts(store["evidences"])
    consistency, fraud = summaries(facts)
    if consistency != store["consistency"] or fraud != store["fraud"]:
        raise ValueError("Snapshot assessment does not match its supporting observations")
    result, route, reason, action, reason_refs = resolve(facts, consistency, fraud)
    assertions = []
    # A reviewer can trace both the declared value and the independently documented
    # value even if the latter is too uncertain to settle the claim.
    for key in REQUIRED:
        if facts.value(key) is None:
            continue
        if key == "deductible_eur" and result != "covered":
            continue
        row = facts.by_key[key][0]
        assertions.append(assertion(key, deepcopy(row["attributes"][key]), row["claim"], facts.refs(key)))
    for gap in facts.by_key["evidence_gap"]:
        assertions.append(assertion("evidence_gap", gap["attributes"]["evidence_gap"], gap["claim"], [gap["evidence_id"]]))
    for row in facts.by_key["photo_observation"]:
        assertions.append(assertion("photo_observation", row["attributes"]["photo_observation"],
                                    row["claim"], [row["evidence_id"]]))
    for finding in consistency["findings"]:
        assertions.append(assertion(finding["kind"], finding["value"], finding["text"], finding["citations"]))
    assertions.append(assertion("coverage_decision", result, reason, reason_refs))
    assertions.append(assertion("route", route, action, reason_refs))
    if fraud["risk"] == "high":
        risk_refs = ordered(facts.refs("incident_type", "description"),
                            *(f["citations"] for f in consistency["findings"] if f["weight"]), facts.supports("C-04"))
    elif mechanical_exclusion(facts):
        risk_refs = ordered(facts.refs("incident_type", "description", "coverage", "repair_zone"), facts.supports("C-02"))
    else:
        risk_refs = facts.refs("incident_type", "description", "incident_date", "quote_date",
                               "declared_amount_eur", "quote_amount_eur", "repair_zone", "evidence_gap")
        if fraud["risk"] == "unknown" and facts.refs("evidence_gap"):
            risk_refs = ordered(risk_refs, facts.supports("C-03"))
    risk_text = {"low": "No scored material contradiction warrants a fraud referral.",
                 "unknown": "Insufficient evidence leaves the fraud risk unknown.",
                 "high": "The scored contradictions warrant investigation and do not establish fraud."}[fraud["risk"]]
    assertions.append(assertion("fraud_risk", {"status": fraud["risk"], "score": fraud["score"]}, risk_text, risk_refs or reason_refs))
    eligible = None
    parts = [reason]
    if result == "covered":
        quote, deductible = facts.value("quote_amount_eur"), facts.value("deductible_eur")
        eligible = json_money(max(0 * quote, quote - deductible))
        calculation = f"The EUR {quote} quote less the EUR {deductible} policy deductible gives an eligible payment of EUR {eligible}"
        calculation += " after applying the zero payment floor." if deductible > quote else "."
        refs = ordered(facts.refs("quote_amount_eur", "deductible_eur"), facts.supports("C-05"))
        assertions.append(assertion("eligible_amount_eur", eligible, calculation, refs))
        parts.append(calculation)
    parts.extend(f["text"] for f in consistency["findings"])
    if result == "undetermined":
        parts.extend(gap["claim"] for gap in facts.by_key["evidence_gap"])
    citations = ordered(*(item["citations"] for item in assertions))
    evidence_confidences = [facts.ids[r]["confidence"] for r in reason_refs if r in facts.ids]
    # Confidence describes support for the coverage outcome. On abstention it is
    # capped at 0.50; it is a conservative reporting convention, not a probability.
    confidence = min(evidence_confidences, default=0.0)
    if result == "covered":
        confidence = min([confidence] + [facts.ids[r]["confidence"] for r in facts.refs(*REQUIRED)])
    if result == "undetermined":
        confidence = min(0.5, confidence)
    return {"claim_id": store["claim_id"], "decision": result, "coverage_decision": result,
            "route": route, "fraud_score": fraud["score"], "fraud_risk": fraud["risk"],
            "fraud_signals": fraud["signals"], "eligible_amount_eur": eligible, "citations": citations,
            "confidence": confidence, "needs_human_review": route != "automatic",
            "explanation": " ".join(parts), "review_action": action, "assertions": assertions}


def validate_decision(decision, store):
    """Verify assertion kind, value, wording and exact support against reconstructed rules.

    A genuine date observation cannot support a deductible. Reconstructing the
    typed assertions checks that distinction and recalculates the payment from
    the cited quote and policy. It also detects claims added only to free text.
    """
    expected = decision_from_facts(store)
    facts = Facts(store["evidences"])
    known = set(facts.ids) | set(facts.clauses)
    if not isinstance(decision, dict):
        raise ValueError("Decision must be an object")
    if not isinstance(decision.get("citations"), list) or not decision["citations"]:
        raise ValueError("Decision requires supporting citations")
    for ref in decision["citations"]:
        if not isinstance(ref, str) or ref not in known:
            raise ValueError(f"Unknown citation {ref}")
    items = decision.get("assertions")
    if not isinstance(items, list) or len(items) != len(expected["assertions"]):
        raise ValueError("Decision has missing or additional assertions")
    for actual, required in zip(items, expected["assertions"]):
        if not isinstance(actual, dict) or not actual.get("citations") or actual != required:
            raise ValueError(f"Unsupported {required['kind']} assertion or citation")
    for key in expected.keys() - {"assertions"}:
        if key not in decision or decision[key] != expected[key]:
            raise ValueError(f"Unsupported decision field or citations: {key}")


def arbitrate(store):
    """Issue a verified decision using only the snapshot, without opening source files."""
    decision = decision_from_facts(store)
    validate_decision(decision, store)
    return decision


def render_letter(decision):
    """Render the coverage explanation, next action and supporting references."""
    return (f"Claim {decision['claim_id']}\n\nDear policyholder,\n\n"
            f"{decision['explanation']}\n\nNext step: {decision['review_action']}\n\n"
            f"References: {', '.join(decision['citations'])}\n\nClaims review team")
