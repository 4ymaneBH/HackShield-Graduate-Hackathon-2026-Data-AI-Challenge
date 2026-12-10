"""Run the public matched-view pair through the document and photo pipelines."""

import json
from pathlib import Path

from vericlaim.pipeline import run_claim


def compare():
    root = Path(__file__).resolve().parents[1] / "data/photo-demo"
    records = []
    for name in ("confirmed", "review"):
        path = root / f"{name}.json"
        baseline = run_claim(path, include_photos=False)
        observed = run_claim(path)
        photo = next(row for row in observed["evidence_store"]["evidences"] if row["source_type"] == "image")
        evidence = photo["attributes"]["photo_observation"]
        records.append({"file": path.name, "source": photo["source_ref"], "status": evidence["status"],
                        "changed_fraction": evidence.get("changed_fraction"), "zone": evidence["zone"],
                        "document_route": baseline["decision"]["route"], "photo_route": observed["decision"]["route"],
                        "photo_eligible_eur": observed["decision"]["eligible_amount_eur"]})
    return records


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))
