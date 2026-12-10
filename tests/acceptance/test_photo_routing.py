from pathlib import Path

import pytest

from vericlaim.pipeline import replay, run_claim


PHOTOS = Path(__file__).resolve().parents[2] / "data" / "photo-demo"


@pytest.mark.parametrize(("case", "status", "route"), [
    ("confirmed", "damage_detected", "automatic"),
    ("review", "no_visible_change", "human_review"),
])
def test_changing_only_the_photograph_changes_the_evidence(case, status, route):
    path = PHOTOS / f"{case}.json"
    assert run_claim(path, include_photos=False)["decision"]["eligible_amount_eur"] == 1550
    bundle = run_claim(path)
    store = bundle["evidence_store"]
    image = next(row for row in store["evidences"] if row["source_type"] == "image")
    assert image["attributes"]["photo_observation"]["status"] == status
    assert bundle["decision"]["route"] == route
    assert image["evidence_id"] in bundle["decision"]["citations"]
    assert replay(store)["decision"] == bundle["decision"]
    if route == "human_review":
        conflict = next(a for a in bundle["decision"]["assertions"] if a["kind"] == "photo_discrepancy")
        supporting_types = {row["source_type"] for row in store["evidences"]
                            if row["evidence_id"] in conflict["citations"]}
        assert supporting_types == {"image", "pdf", "form"}
        assert bundle["decision"]["eligible_amount_eur"] is None
