"""Retrieve the implemented synthetic contract clauses and compare independent evidence."""

from collections import defaultdict
from copy import deepcopy
from datetime import date
from decimal import Decimal
import re
import unicodedata


FORM = ("incident_type", "incident_date", "description", "declared_amount_eur")
DOCUMENT = ("quote_amount_eur", "quote_date", "repair_zone")
POLICY = ("coverage", "effective_from", "effective_to", "deductible_eur")
REQUIRED = FORM + DOCUMENT + POLICY
THRESHOLD = 0.70
MIN_CONFIDENCE = 0.80

# Rules implement these particular contract provisions. A new wording needs review
# before the same identifier can authorize a payment, exclusion or fraud referral.
TERMS = {
    "C-01": "Collision damage is covered when the incident occurs between the policy effective dates and the reported damage is consistent with the declared event.",
    "C-02": "Mechanical failure without an insured collision is excluded from `collision_damage` coverage.",
    "C-03": "The claimant must provide a description of the incident and reasonable evidence of the damage. Missing evidence does not prove fraud; it requires human review.",
    "C-04": "Material contradictions between the declared date, the damage description, the repair estimate and available history require a fraud review. A fraud signal is not, by itself, proof of fraud.",
    "C-05": "When a covered claim is accepted, the deductible stated in the policy is subtracted from the eligible repair amount.",
}


def normalized(value):
    text = unicodedata.normalize("NFKD", str(value).casefold())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c))))


def json_money(value):
    return int(value) if value == value.to_integral_value() else float(value)


def source_for(key):
    if key == "photo_observation":
        return "image"
    if key in DOCUMENT:
        return "pdf"
    if key in POLICY or key == "clause_id":
        return "contract"
    return "form"


class Facts:
    """Index sourced observations. Multiple observations never silently overwrite one another."""

    def __init__(self, evidences):
        self.by_key = defaultdict(list)
        self.ids = {}
        self.clauses = {}
        for observation in evidences:
            eid = observation["evidence_id"]
            if eid in self.ids:
                raise ValueError(f"Duplicate evidence ID {eid}")
            self.ids[eid] = observation
            attributes = observation.get("attributes", {})
            for key in attributes.keys() & set((*REQUIRED, "evidence_gap", "clause_id", "photo_observation")):
                if key != "evidence_gap" and observation["source_type"] != source_for(key):
                    raise ValueError(f"{eid} cannot support {key} from {observation['source_type']}")
                self.by_key[key].append(observation)
            clause = attributes.get("clause_id")
            if clause:
                if clause in self.clauses:
                    raise ValueError(f"Duplicate contract clause {clause}")
                if (clause in TERMS and " ".join(attributes.get("passage", "").split()) == TERMS[clause]
                        and attributes.get("passage") == observation["claim"]
                        and observation.get("source_ref", "").endswith("#" + clause)):
                    self.clauses[clause] = eid

    def refs(self, *keys):
        return list(dict.fromkeys(row["evidence_id"] for key in keys for row in self.by_key[key]))

    def value(self, key):
        rows = self.by_key[key]
        if not rows:
            return None
        values = [row["attributes"][key] for row in rows]
        if any(value != values[0] for value in values):
            return None
        value = values[0]
        if key in ("incident_date", "quote_date", "effective_from", "effective_to"):
            try:
                return date.fromisoformat(value)
            except (TypeError, ValueError):
                return None
        if key.endswith("_eur"):
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                return None
            amount = Decimal(str(value))
            return amount if amount.is_finite() and amount >= 0 and amount.as_tuple().exponent >= -2 else None
        if key == "coverage" and isinstance(value, list):
            return value if value and all(isinstance(v, str) and v.strip() for v in value) else None
        return value if isinstance(value, str) and value.strip() else None

    def supports(self, *clauses):
        return [ref for clause in clauses if clause in self.clauses for ref in (self.clauses[clause], clause)]

    def reliable(self, *keys):
        return all(self.value(k) is not None and all(row["confidence"] >= MIN_CONFIDENCE
                   for row in self.by_key[k]) for k in keys)


def incident_kind(facts):
    value = normalized(facts.value("incident_type"))
    if value in {"collision", "accident collision", "choc"}:
        return "collision"
    if value in {"mechanical failure", "engine failure", "panne mecanique"}:
        return "mechanical"
    return "unknown"


def without_collision(facts):
    return bool(re.search(r"\b(without (?:an? |any )?(?:insured )?(?:impact|collision)|no (?:impact|collision)|sans (?:choc|collision))\b",
                          normalized(facts.value("description"))))


def collision_coverage(facts):
    coverage = facts.value("coverage") or []
    items = [coverage] if isinstance(coverage, str) else coverage
    return any(normalized(item) in {"collision damage", "collision", "dommages collision"} for item in items)


def mechanical_exclusion(facts):
    if not facts.reliable("incident_type", "description", "coverage") or not without_collision(facts):
        return False
    coverage = facts.value("coverage")
    items = [coverage] if isinstance(coverage, str) else coverage
    understood = {"collision damage", "collision", "dommages collision", "third party liability", "theft", "glass"}
    return incident_kind(facts) == "mechanical" and all(normalized(item) in understood for item in items)


def zone_conflict(first, second):
    """Opposing explicit locations in the same dimension conflict; an unspecified side does not."""
    def sides(value):
        words = set(normalized(value).split())
        return [bool(words & group) for group in ({"front", "avant"}, {"rear", "back", "arriere"},
                                                   {"left", "gauche"}, {"right", "droit", "droite"})]
    a, b = sides(first), sides(second)
    return any(a[i] and not a[j] and b[j] and not b[i] for i, j in ((0, 1), (1, 0), (2, 3), (3, 2)))


def matching_panel_photos(facts):
    """A panel may support a specific repair only when its location matches the quote.

    An intact rear panel cannot contradict a left-front repair. The camera registration
    and pixel-quality checks belong to the upstream specialist and travel in the snapshot.
    """
    tokens = {"avant": "front", "arriere": "rear", "gauche": "left",
              "droite": "right", "droit": "right", "back": "rear"}

    def location(text):
        words = (tokens.get(word, word) for word in normalized(text).split())
        return {word for word in words if word in {"front", "rear", "left", "right"}}

    quote_zone = location(facts.value("repair_zone"))
    for row in facts.by_key["photo_observation"]:
        obs = row["attributes"]["photo_observation"]
        if not isinstance(obs, dict) or obs.get("quality") != "usable" or row["confidence"] < MIN_CONFIDENCE:
            continue
        photo_zone = location(obs.get("zone"))
        if photo_zone and photo_zone == quote_zone:
            yield row, obs


def compare(facts):
    """Use additive triage weights, capped at 1; these are not calibrated probabilities.

    A difference of at least EUR 500 and 25% of the documented quote contributes
    0.70, and any pre-incident quote contributes 0.70. Either meets the 0.70
    referral threshold for a relevant collision with reliable sources. Smaller
    differences remain visible for reconciliation with zero fraud weight. An
    independently excluded mechanical loss carries zero quote-discrepancy weight.
    Location disagreements require human clarification; location alone is not a
    scored fraud signal. Missing evidence contributes zero and can leave risk unknown.
    """
    findings = []
    relevant = incident_kind(facts) == "collision" and not without_collision(facts)
    def add(kind, value, text, keys, weight=0):
        findings.append({"kind": kind, "value": value, "text": text, "citations": facts.refs(*keys),
                         "weight": weight if relevant and facts.reliable("incident_type", *keys) else 0})

    declared, quote = (facts.value(key) for key in ("declared_amount_eur", "quote_amount_eur"))
    if declared is not None and quote is not None and declared != quote:
        delta = abs(declared - quote)
        material = delta >= 500 and delta >= quote * Decimal("0.25")
        add("amount_difference", json_money(delta), f"The declaration is EUR {declared} and the quote is EUR {quote}, a difference of EUR {delta}.",
            ("declared_amount_eur", "quote_amount_eur"), THRESHOLD if material else 0)
    incident, quoted = (facts.value(key) for key in ("incident_date", "quote_date"))
    if incident and quoted and quoted < incident:
        days = (incident - quoted).days
        add("preceding_quote", days, f"The quote dated {quoted} precedes the reported incident on {incident} by {days} days.",
            ("incident_date", "quote_date"), THRESHOLD)
    if facts.value("repair_zone") and facts.value("description"):
        if mechanical_exclusion(facts):
            add("limited_quote_relevance", facts.value("repair_zone"),
                f"The estimate describes {facts.value('repair_zone')}. It cannot establish an insured collision for the reported mechanical failure.",
                ("description", "incident_type", "coverage", "repair_zone"))
        elif zone_conflict(facts.value("description"), facts.value("repair_zone")):
            add("zone_conflict", facts.value("repair_zone"),
                f"The declared damage location and the quoted repair location ({facts.value('repair_zone')}) disagree.",
                ("description", "repair_zone"))
    if relevant and facts.reliable("repair_zone"):
        for row, obs in matching_panel_photos(facts):
            if obs["status"] == "no_visible_change":
                findings.append({
                    "kind": "photo_discrepancy", "value": obs["zone"], "weight": 0,
                    "text": f"The quote lists repairs to {facts.value('repair_zone')}. "
                            f"The matched {obs['zone']} panel shows no detectable change in the supplied view.",
                    "citations": [row["evidence_id"], *facts.refs("repair_zone", "description")],
                })
    return findings


def required_gaps(facts):
    return [k for k in REQUIRED if not facts.reliable(k)]


def summaries(facts):
    findings = compare(facts)
    score = min(1.0, round(sum(f["weight"] for f in findings), 2))
    gaps = required_gaps(facts)
    excluded = mechanical_exclusion(facts)
    if score >= THRESHOLD:
        risk = "high"
    elif not excluded and (gaps or facts.refs("evidence_gap") or incident_kind(facts) != "collision" or without_collision(facts)):
        risk = "unknown"
    else:
        risk = "low"
    issues = [f["text"] for f in findings]
    issues.extend(facts.ids[ref]["claim"] for ref in facts.refs("evidence_gap"))
    if gaps:
        issues.append("Missing, conflicting or low-confidence fields: " + ", ".join(gaps))
    consistency = {"status": "inconsistent" if score >= THRESHOLD else "ambiguous" if issues else "consistent",
                   "issues": issues, "findings": findings, "unresolved_fields": gaps}
    fraud = {"score": score, "risk": risk, "threshold": THRESHOLD,
             "signals": [f["text"] for f in findings if f["weight"] > 0]}
    return consistency, fraud


def assess(extraction, contract_text):
    """Produce a replayable snapshot from extraction and the supplied contract text."""
    evidences = deepcopy(extraction["evidences"])
    facts = Facts(evidences)
    consistency, fraud = summaries(facts)
    selected = {"C-03"}
    if incident_kind(facts) == "collision":
        selected.add("C-01")
        if facts.value("quote_amount_eur") is not None:
            selected.add("C-05")
    if incident_kind(facts) == "mechanical":
        selected.add("C-02")
    if fraud["signals"]:
        selected.add("C-04")
    headings = list(re.finditer(r"^##\s+Clause\s+(C-\d+)\s*[-–—]\s*(.+?)\s*$",
                                contract_text, re.MULTILINE | re.IGNORECASE))
    for index, match in enumerate(headings):
        clause = match[1].upper()
        if clause not in selected:
            continue
        end = headings[index + 1].start() if index + 1 < len(headings) else len(contract_text)
        passage = contract_text[match.end():end].strip()
        evidences.append({"evidence_id": f"ev-clause-{clause.lower()}", "source_type": "contract",
                          "source_ref": f"{extraction.get('contract_ref', 'auto-policy-synthetic.md')}#{clause}",
                          "claim": passage, "confidence": 1.0,
                          "attributes": {"clause_id": clause, "heading": match[2].strip(), "passage": passage}})
    return {"claim_id": extraction["claim_id"], "domain": "auto", "evidences": evidences,
            "fraud": fraud, "consistency": consistency, "events": deepcopy(extraction.get("events", []))}
