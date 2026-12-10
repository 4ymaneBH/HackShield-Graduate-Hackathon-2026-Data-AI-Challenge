"""Replay the separate NHTSA event with the filed geometry and labels."""

import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from vericlaim.pipeline import run_claim


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def measure():
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    actual_method = hashlib.sha256((ROOT / "vericlaim/photo.py").read_text(encoding="utf-8").encode()).hexdigest()
    if actual_method != manifest["method_sha256_utf8_lf"]:
        raise ValueError("The photographic method differs from the evaluated version.")
    records = []
    with TemporaryDirectory() as directory:
        data = Path(directory)
        case = data / "case"
        case.mkdir()
        contracts = data / "synthetic-dataset" / "contracts"
        contracts.mkdir(parents=True)
        shutil.copyfile(ROOT / "data/synthetic-dataset/contracts/auto-policy-synthetic.md",
                        contracts / "auto-policy-synthetic.md")
        for frame in [manifest["reference"], *manifest["cases"]]:
            path = HERE / frame["file"]
            if hashlib.sha256(path.read_bytes()).hexdigest() != frame["sha256"]:
                raise ValueError(f"Unexpected image bytes in {path.name}")
            shutil.copyfile(path, case / path.name)
        # Keep the form and document fixed across both photographic substitutions.
        claim = json.loads((ROOT / "data/photo-demo/confirmed.json").read_text(encoding="utf-8"))
        claim["claim_id"] = "PHOTO-EVAL-10119"
        claim["incident"]["description"] = "Collision with reported visible damage to the front-right panel."
        (case / "estimate.txt").write_text(
            "Date du devis: 2026-11-18\nZone: aile avant droite\nMontant total TTC: 1850 EUR\n", encoding="utf-8")
        path = case / "claim.json"
        for entry in manifest["cases"]:
            claim["attachments"] = [{"type": "txt", "path": "estimate.txt"},
                                    {**manifest["geometry"], "path": entry["file"]}]
            path.write_text(json.dumps(claim), encoding="utf-8")
            baseline = run_claim(path, include_photos=False)["decision"]
            bundle = run_claim(path)
            observation, = [ev for ev in bundle["evidence_store"]["evidences"] if ev["source_type"] == "image"]
            photo = observation["attributes"]["photo_observation"]
            records.append({"file": entry["file"], "expected_status": entry["visual_label"],
                            "expected_route": entry["route_label"], "observed": photo,
                            "source_ref": observation["source_ref"],
                            "document_route": baseline["route"], "photo_route": bundle["decision"]["route"]})
    conflicts = [r for r in records if r["expected_route"] == "human_review"]
    return {"events": 1, "assessments": len(records),
            "correct_visual_findings": sum(r["observed"]["status"] == r["expected_status"] for r in records),
            "visual_abstentions": sum(r["observed"]["status"] == "insufficient" for r in records),
            "correct_routes_document_only": sum(r["document_route"] == r["expected_route"] for r in records),
            "correct_routes_with_photos": sum(r["photo_route"] == r["expected_route"] for r in records),
            "conflicts": len(conflicts),
            "conflicts_routed_to_review": sum(r["photo_route"] == "human_review" for r in conflicts),
            "records": records}


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
