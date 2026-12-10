"""Fixed processing stages and the independently replayable decision boundary."""

import json
from functools import lru_cache
from pathlib import Path
from time import perf_counter

from jsonschema import Draft202012Validator

from .assessment import assess
from .decision import arbitrate, render_letter
from .extract import extract
from .intake import load_claim


class RejectedResult(ValueError):
    def __init__(self, state, reason):
        super().__init__(reason)
        self.state = state


@lru_cache(maxsize=1)
def _validator():
    schema = Path(__file__).resolve().parents[1] / "contracts/evidence-store.schema.json"
    return Draft202012Validator(json.loads(schema.read_text(encoding="utf-8")))


def replay(store):
    """Only the supplied snapshot and the static schema are available here."""
    error = next(_validator().iter_errors(store), None)
    if error:
        raise RejectedResult("schema_invalid", f"{error.json_path}: {error.message}")
    try:
        decision = arbitrate(store)
    except (ValueError, TypeError, KeyError, ArithmeticError) as error:
        raise RejectedResult("citation_invalid", str(error)) from error
    return {"decision": decision, "letter": render_letter(decision)}


def run_claim(path, claim_id=None, *, include_photos=True):
    start = perf_counter()
    claim = load_claim(Path(path), claim_id)
    loaded = perf_counter()
    extraction = extract(claim)
    extracted = perf_counter()
    if include_photos and any(item["type"] == "image" for item in claim["attachments"]):
        from .photo import enrich_photos
        extraction = enrich_photos(claim, extraction)
    inspected = perf_counter()
    try:
        contract = Path(claim["contract_path"]).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        contract = ""
        extraction["events"].append({"stage": "contract", "state": "extraction_failed",
                                     "reason": f"Contract unavailable: {type(error).__name__}"})
    store = assess(extraction, contract)
    assessed = perf_counter()
    bundle = replay(store)
    finished = perf_counter()
    events = list(store["events"])
    if bundle["decision"]["needs_human_review"]:
        events.append({"stage": "arbiter", "state": "needs_human_review",
                       "reason": bundle["decision"]["review_action"]})
    return {
        **bundle, "evidence_store": store, "events": events,
        "timings_ms": {"intake": (loaded - start) * 1000, "extraction": (extracted - loaded) * 1000,
                       "photo": (inspected - extracted) * 1000, "assessment": (assessed - inspected) * 1000,
                       "arbitration": (finished - assessed) * 1000, "total": (finished - start) * 1000},
    }
