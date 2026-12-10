import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUITE = Path(__file__).resolve().parent
PUBLIC = ROOT / "data/synthetic-dataset"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def materialize(directory):
    """Build ordinary input files from reserved observations, without access to decisions."""
    contract = directory / "contracts" / "auto-policy-synthetic.md"
    contract.parent.mkdir(parents=True)
    shutil.copyfile(PUBLIC / "contracts" / contract.name, contract)
    claims, policies, truths = [], [], {}
    for cid, date, kind, desc, amount, deductible, coverage, doc in load(SUITE / "reserved/inputs.json"):
        policy = f"P-{cid}"
        ref = f"estimate-{cid}.txt"
        claim = {"claim_id": cid, "policy_id": policy, "estimated_amount_eur": amount,
                 "incident": {"date": date, "type": kind, "description": desc},
                 "attachments": [ref] if doc is not None else []}
        fields = dict(incident_date=date, incident_type=kind, description=desc, declared_amount_eur=amount,
                      deductible_eur=deductible, coverage=[coverage], effective_from="2026-01-01",
                      effective_to="2026-12-31")
        if isinstance(doc, list):
            quoted, total, zone = doc
            fields.update(quote_date=quoted, repair_zone=zone)
            lines = ["DEVIS DE REPARATION", f"Zone: {zone}", f"Date du devis: {quoted}"]
            if total is not None:
                fields["quote_amount_eur"] = total
                lines.append(f"Montant total TTC: {total:.2f} EUR")
            (directory / ref).write_text("\n".join(lines), encoding="utf-8")
        elif doc == "illegible":
            (directory / ref).write_bytes(b"\xff\x00\x07")
        policies.append({"policy_id": policy, "product": "auto", "effective_from": fields["effective_from"],
                         "effective_to": fields["effective_to"], "coverage": [coverage], "deductible_eur": deductible})
        claims.append(claim)
        truths[cid] = fields
    claims_path = directory / "claims.json"
    claims_path.write_text(json.dumps(claims, indent=2), encoding="utf-8")
    (directory / "policies.json").write_text(json.dumps(policies, indent=2), encoding="utf-8")
    return claims_path, truths
