"""Read either published claim format and retain the source of each observation."""

import json
import math
import os
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path, PureWindowsPath


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read {path.name}: {exc}") from exc


def _string(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")
    return value.strip()


def _row(rows, field, value, filename):
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"{filename} must contain a list of records")
    matches = [(i, row) for i, row in enumerate(rows) if row.get(field) == value]
    if len(matches) != 1:
        raise ValueError(f"Expected one {field}={value} in {filename}, found {len(matches)}")
    return matches[0]


def iso_date(value, name):
    try:
        return date.fromisoformat(_string(value, name)).isoformat()
    except ValueError as exc:
        raise ValueError(f"{name} must be a valid ISO date") from exc


def _amount(value, name):
    if type(value) not in (int, float) or value < 0 or (isinstance(value, float) and not math.isfinite(value)):
        raise ValueError(f"{name} must be a finite, nonnegative number")
    return value


def words(value):
    bare = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in bare if not unicodedata.combining(c))))


def _local_file(reference, base, allowed):
    windows_path = PureWindowsPath(reference)
    if windows_path.drive or windows_path.root or ":" in reference or "\x00" in reference:
        raise ValueError("Attachment path must be a relative file path")
    reference = reference.replace("\\", "/")
    path = (base / reference).resolve()
    if not any(path.is_relative_to(root) for root in allowed):
        raise ValueError(f"Attachment path outside the claim data: {reference}")
    return path, reference


def _box(value, name):
    if (not isinstance(value, list) or len(value) != 4
            or not all(type(v) in (int, float) and 0 <= v <= 1 for v in value)
            or value[0] >= value[2] or value[1] >= value[3]):
        raise ValueError(f"{name} must be normalized [left, top, right, bottom]")
    return value


def _attachment(item, base, allowed, source):
    if isinstance(item, dict):
        reference = _string(item.get("path"), "attachment path")
        kind = _string(item.get("type"), "attachment type").casefold()
    else:
        reference = _string(item, "attachment path")
        kind = Path(reference).suffix.lower().lstrip(".")
    path, reference = _local_file(reference, base, allowed)
    if kind in {"pdf", "txt", "text", "document", "estimate", "repair_estimate"}:
        kind = "estimate"
    elif kind in {"image", "jpg", "jpeg", "png", "webp", "bmp", "tif", "tiff", "svg"}:
        kind = "image"
    else:
        raise ValueError(f"Unsupported attachment type: {kind}")
    attachment = {"type": kind, "path": str(path), "ref": reference, "claim_ref": source}
    if kind == "image" and isinstance(item, dict):
        if "reference_path" in item:
            ref_path, ref_name = _local_file(_string(item["reference_path"], "reference_path"), base, allowed)
            attachment.update(reference_path=str(ref_path), reference_ref=ref_name)
        if "view" in item:
            attachment["view"] = _string(item["view"], "view")
        if "anchor_bbox" in item:
            attachment["anchor_bbox"] = _box(item["anchor_bbox"], "anchor_bbox")
        if "panel_regions" in item:
            regions = item["panel_regions"]
            if not isinstance(regions, dict) or len(regions) > 16:
                raise ValueError("panel_regions must map up to sixteen panel names to boxes")
            attachment["panel_regions"] = {
                _string(zone, "zone"): _box(box, "panel region") for zone, box in regions.items()
            }
    return attachment


def load_claim(path: Path, claim_id=None) -> dict:
    path = Path(path).resolve()
    if path.suffix.lower() != ".json":
        raise ValueError("Expected a JSON claim file")
    incoming = _read(path)
    pack = isinstance(incoming, list)
    base = path.parent
    claim_ref = f"{path.name}#"
    allowed = [base]
    if pack:
        if not claim_id:
            raise ValueError("Select a claim from this list with --case")
        index, raw = _row(incoming, "claim_id", claim_id, path.name)
        claim_ref += f"/{index}"
        policy_id = _string(raw.get("policy_id"), "policy_id")
        policies = base / "policies.json"
        policy_index, policy = _row(_read(policies), "policy_id", policy_id, policies.name)
        policy_ref = f"{policies.name}#/{policy_index}"
        contract = base / "contracts" / "auto-policy-synthetic.md"
        allowed.append(base.parent / "sample-claim")
    elif isinstance(incoming, dict):
        raw = incoming
        if claim_id is not None and raw.get("claim_id") != claim_id:
            raise ValueError(f"Claim {claim_id} does not match the input file")
        policy = raw.get("policy")
        if not isinstance(policy, dict):
            raise ValueError("Expected an embedded policy object")
        policy_id = _string(policy.get("policy_id"), "policy.policy_id")
        if raw.get("policy_id", policy_id) != policy_id:
            raise ValueError("policy_id differs from the embedded policy")
        policy_ref = f"{claim_ref}/policy"
        contract = base.parent / "synthetic-dataset" / "contracts" / "auto-policy-synthetic.md"
    else:
        raise ValueError("Expected a claim object or list of claims")

    if raw.get("domain", "auto") != "auto":
        raise ValueError("Only the auto domain is supported")
    if "declared_at" in raw:
        try:
            datetime.fromisoformat(_string(raw["declared_at"], "declared_at").replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("declared_at must be a valid ISO timestamp") from exc
    incident = raw.get("incident", {})
    if not isinstance(incident, dict):
        raise ValueError("incident must be an object")
    incident = dict(incident)
    for field in ("type", "description"):
        if incident.get(field) is not None:
            incident[field] = _string(incident[field], f"incident.{field}")
    if incident.get("date") is not None:
        incident["date"] = iso_date(incident["date"], "incident.date")

    policy = dict(policy)
    for key in ("effective_from", "effective_to"):
        if policy.get(key) is not None:
            policy[key] = iso_date(policy[key], key)
    if policy.get("effective_from") and policy.get("effective_to") and policy["effective_from"] > policy["effective_to"]:
        raise ValueError("Policy effective_to precedes effective_from")
    if policy.get("deductible_eur") is not None:
        _amount(policy["deductible_eur"], "deductible_eur")
    coverage = policy.get("coverage")
    if coverage is not None:
        if isinstance(coverage, str):
            coverage = [coverage]
        if not isinstance(coverage, list):
            raise ValueError("coverage must be a list of names or a name")
        names = [words(_string(item, "coverage name")) for item in coverage]
        aliases = {"dommages collision": "collision_damage", "dommage collision": "collision_damage"}
        policy["coverage"] = [aliases.get(name, name.replace(" ", "_")) for name in names]
    amount_source = raw if "estimated_amount_eur" in raw else incident
    amount_ref = claim_ref if amount_source is raw else f"{claim_ref}/incident"
    amount = amount_source.get("estimated_amount_eur")
    if amount is not None:
        _amount(amount, "estimated_amount_eur")

    items = raw.get("attachments", [])
    if not isinstance(items, list):
        raise ValueError("attachments must be a list")
    attachments = [_attachment(item, base, allowed, f"{claim_ref}/attachments/{i}") for i, item in enumerate(items)]
    return {
        "claim_id": _string(raw.get("claim_id"), "claim_id"), "domain": "auto",
        "incident": incident, "claim_ref": claim_ref, "policy": policy, "policy_ref": policy_ref,
        "declared_amount_eur": amount, "amount_ref": f"{amount_ref}/estimated_amount_eur",
        "attachments": attachments, "contract_path": str(contract),
        "contract_ref": Path(os.path.relpath(contract, base)).as_posix(),
        "attachments_ref": f"{claim_ref}/attachments" if "attachments" in raw else claim_ref,
    }
