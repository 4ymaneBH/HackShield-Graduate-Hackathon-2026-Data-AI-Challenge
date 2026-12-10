"""Build field-level observations from the claim, selected policy and repair estimates."""

import math
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from .intake import iso_date, words
from .repair_document import read_estimate_fields


def _incident_type(incident):
    label = words(incident.get("type") or "")
    if label:
        aliases = {"dommages collision": "collision", "panne mecanique": "mechanical_failure"}
        return aliases.get(label, label.replace(" ", "_")), "type", 1.0
    description = words(incident.get("description") or "")
    if re.search(r"\b(without (?:an? )?collision|sans collision)\b", description):
        if re.search(r"\b(engine failure|mechanical failure|panne moteur|panne mecanique)\b", description):
            return "mechanical_failure", "description", 0.9
    elif re.match(r"^(choc lateral|lateral impact|front impact)\b", description):
        return "collision", "description", 0.9
    return None, "type", 1.0


def _quote_amount(text):
    value = re.sub(r"\s*(EUR|€)\s*$", "", text, flags=re.I).strip()
    # Spaces group thousands in French, while a comma or dot can mark cents.
    if re.fullmatch(r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[,.]\d{1,2})?", value):
        value = re.sub(r"\s", "", value)
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d{2})?", value):
        value = value.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d{2})?", value):
        value = value.replace(".", "")
    if not re.fullmatch(r"\d+(?:[.,]\d{1,2})?", value):
        raise ValueError("invalid euro total")
    decimal = Decimal(value.replace(",", "."))
    if decimal == decimal.to_integral_value():
        return int(decimal)
    amount = float(decimal)
    if not math.isfinite(amount) or Decimal(str(amount)) != decimal:
        raise ValueError("unsupported euro total precision")
    return amount


def _document_value(field):
    if field.key == "quote_amount_eur":
        return _quote_amount(field.text)
    if field.key == "quote_date":
        if re.fullmatch(r"\d{2}/\d{2}/\d{4}", field.text):
            return datetime.strptime(field.text, "%d/%m/%Y").date().isoformat()
        return iso_date(field.text, "quote_date")
    return field.text


def extract(claim) -> dict:
    evidences = []
    events = []

    def observe(eid, source, ref, key, value, confidence=1.0):
        description = str(value) if key == "evidence_gap" else f"{key.replace('_', ' ')}: {value}"
        evidences.append({
            "evidence_id": "ev-" + eid.replace("_", "-"), "source_type": source,
            "source_ref": ref, "claim": description, "confidence": confidence, "attributes": {key: value},
        })

    def event(stage, state, reason):
        events.append({"stage": stage, "state": state, "reason": reason})

    def gap(eid, source, ref, reason, stage, state="extraction_failed"):
        observe("gap-" + eid, source, ref, "evidence_gap", reason)
        event(stage, state, reason)

    def optional(prefix, source, ref, key, value, confidence=1.0):
        if value is None:
            record = claim["policy_ref"] if source == "contract" else claim["claim_ref"]
            gap(prefix + key, source, record, f"Obtain {key} from the {source} record.", source)
        else:
            observe(prefix + key, source, ref, key, value, confidence)

    form = claim["claim_ref"]
    incident = claim["incident"]
    kind, kind_field, confidence = _incident_type(incident)
    optional("form-", "form", f"{form}/incident/{kind_field}", "incident_type", kind, confidence)
    optional("form-", "form", f"{form}/incident/date", "incident_date", incident.get("date"))
    optional("form-", "form", f"{form}/incident/description", "description", incident.get("description"))
    optional("form-", "form", claim["amount_ref"], "declared_amount_eur", claim["declared_amount_eur"])
    for key in ("coverage", "effective_from", "effective_to", "deductible_eur"):
        optional("policy-", "contract", f"{claim['policy_ref']}/{key}", key, claim["policy"].get(key))

    documents = 0
    for index, attachment in enumerate(claim["attachments"], 1):
        path = Path(attachment["path"])
        ref = attachment["ref"]
        if attachment["type"] == "image":
            if path.is_file():
                event("image", "skipped", f"{ref}: image not processed by form-and-document extraction.")
            else:
                event("image", "low_quality", f"{ref}: image file is unavailable.")
            continue
        documents += 1
        eid = f"document-{index}-"
        try:
            fields = read_estimate_fields(path)
        except Exception as exc:
            # A corrupt file or third-party PDF decoder may fail in several ways.
            # Keep the form and policy observations and identify the affected attachment.
            gap(eid + "unavailable", "form", attachment["claim_ref"],
                f"Obtain a readable repair estimate for {ref} ({type(exc).__name__}).",
                "repair_document", "low_quality")
            continue
        if not fields:
            gap(eid + "unusable", "form", attachment["claim_ref"],
                f"Obtain a readable repair estimate for {ref}: no labeled estimate fields recovered.",
                "repair_document", "low_quality")
            continue
        damaged = False
        for key in ("quote_amount_eur", "quote_date", "repair_zone"):
            matches = [field for field in fields if field.key == key]
            try:
                values = [_document_value(field) for field in matches]
                if not values or any(value != values[0] for value in values):
                    raise ValueError("missing or conflicting entries")
            except ValueError as exc:
                gap(eid + key, "form", attachment["claim_ref"],
                    f"Verify {key} on repair estimate {ref} ({exc}).", "repair_document")
                damaged = True
                continue
            first = matches[0]
            location = f"page={first.page}&line={first.line}" if first.page else f"line={first.line}"
            observe(eid + key, "pdf", f"{ref}#{location}", key, values[0], 0.99)
        if not damaged:
            event("repair_document", "processed", f"Read the total, date and repair zone from {ref}.")
    if not documents:
        gap("repair-estimate", "form", claim["attachments_ref"], "Obtain the missing repair estimate.",
            "repair_document")
    return {"claim_id": claim["claim_id"], "evidences": evidences, "events": events,
            "contract_ref": claim["contract_ref"]}
