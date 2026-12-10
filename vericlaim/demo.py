"""Local, read-only reviewer for the public claim fixtures."""

import argparse
import json
import shutil
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlencode, urlsplit

from .pipeline import run_claim

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PACK = DATA / "synthetic-dataset"
PDF = ROOT / "tests/fixtures/repair-estimate.pdf"
CASES = {
    "CLM-SYN-001": "Parking collision",
    "CLM-SYN-002": "Missing estimate",
    "CLM-SYN-003": "Conflicting estimate",
    "CLM-SYN-004": "Mechanical failure",
    "confirmed": "Panel change",
    "review": "Panel review",
}
PHOTOS = {"confirmed", "review"}


def h(value):
    return escape(str(value), quote=True)


@contextmanager
def dossier(case, deductible, pdf):
    if case in PHOTOS:
        yield DATA / "photo-demo" / (case + ".json"), None
    elif case != "CLM-SYN-001" or (deductible is None and not pdf):
        yield PACK / "claims.json", case
    else:
        with TemporaryDirectory() as temp:
            pack = Path(temp) / "synthetic-dataset"
            sample = Path(temp) / "sample-claim"
            pack.mkdir()
            sample.mkdir()
            shutil.copytree(PACK / "contracts", pack / "contracts")
            claims = json.loads((PACK / "claims.json").read_text(encoding="utf-8-sig"))
            policies = json.loads((PACK / "policies.json").read_text(encoding="utf-8-sig"))
            claim = next(row for row in claims if row["claim_id"] == case)
            policy = next(row for row in policies if row["policy_id"] == claim["policy_id"])
            if deductible is not None:
                policy["deductible_eur"] = float(deductible)
            for idx, ref in enumerate(claim["attachments"]):
                source = PACK / ref
                if pdf and source.name == "repair-estimate.txt":
                    source = PDF
                    claim["attachments"][idx] = "../sample-claim/" + PDF.name
                shutil.copyfile(source, sample / source.name)
            (pack / "claims.json").write_text(json.dumps(claims), encoding="utf-8")
            (pack / "policies.json").write_text(json.dumps(policies), encoding="utf-8")
            yield pack / "claims.json", case


def attachments(path, case):
    """Build a case-scoped allowlist from the checked-in dossier only."""
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    row = next(row for row in data if row["claim_id"] == case) if case else data
    assets = {}
    for item in row["attachments"]:
        names = [item["path"], item.get("reference_path")] if isinstance(item, dict) else [item]
        for name in filter(None, names):
            candidate = (path.parent / name).resolve()
            if candidate.is_relative_to(path.parent.parent.resolve()) and candidate.suffix.lower() in {".pdf", ".jpg", ".jpeg", ".png"}:
                assets[name] = candidate
    return assets


def source_detail(ev, path, case, assets, pdf):
    ref, _, location = ev["source_ref"].partition("#")
    attrs = ev["attributes"]
    if ref in assets:
        file = assets[ref]
        url = "/asset?" + urlencode({"case": case, "name": ref, "pdf": int(pdf)})
        if file.suffix.lower() == ".pdf":
            page = parse_qs(location).get("page", ["1"])[0]
            return f'<a target="_blank" rel="noopener" href="{h(url)}#page={h(page)}">Open estimate · page {h(page)}</a>'
        return f'<a href="{h(url)}" target="_blank" rel="noopener"><img src="{h(url)}" loading="lazy" alt="Cited vehicle photograph"></a><pre>{h(json.dumps(attrs, indent=2, ensure_ascii=False))}</pre>'
    if ref in {path.name, "policies.json"}:
        raw = json.loads((path.parent / ref).read_text(encoding="utf-8-sig"))
        for key in location.strip("/").split("/") if location.strip("/") else []:
            raw = raw[int(key)] if isinstance(raw, list) else raw[key]
        return f'<pre>{h(json.dumps(raw, ensure_ascii=False, indent=2))}</pre>'
    if ref.endswith("repair-estimate.txt") and (path.parent / ref).resolve().is_relative_to(path.parent.parent):
        return f'<pre>{h((path.parent / ref).read_text(encoding="utf-8-sig"))}</pre>'
    return f'<p>{h(attrs.get("passage", ev["claim"]))}</p>'


def options(query):
    case = query.get("case", ["CLM-SYN-001"])[0]
    if case not in CASES:
        raise ValueError("Unknown case.")
    value = query.get("deductible", [""])[0]
    pdf = case == "CLM-SYN-001" and query.get("pdf") == ["1"]
    deductible = None
    if case == "CLM-SYN-001" and value:
        try:
            deductible = Decimal(value)
            if not deductible.is_finite() or not 0 <= deductible <= 1_000_000 or deductible != deductible.quantize(Decimal(".01")):
                raise ValueError
        except (InvalidOperation, ValueError):
            raise ValueError("Enter a deductible between EUR 0 and 1,000,000 with up to two decimal places.") from None
    return case, deductible, pdf


def render(query):
    case, deductible, pdf = options(query)
    with dossier(case, deductible, pdf) as (path, selector):
        bundle = run_claim(path, selector)
        decision = bundle["decision"]
        assets = attachments(path, selector)
        photo_pair = ""
        if case in PHOTOS:
            claim = json.loads(path.read_text(encoding="utf-8-sig"))
            item = next(row for row in claim["attachments"] if row["type"] == "image")
            regions = []
            for evidence in bundle["evidence_store"]["evidences"]:
                observation = evidence["attributes"].get("photo_observation", {})
                if observation.get("bbox") and evidence["source_ref"].partition("#")[0] == item["path"]:
                    x1, y1, x2, y2 = observation["bbox"]
                    style = f"left:{100*x1:.2f}%;top:{100*y1:.2f}%;width:{100*(x2-x1):.2f}%;height:{100*(y2-y1):.2f}%"
                    regions.append(f'<span class="region" aria-hidden="true" style="{style}"></span>')
            figures = []
            for key, label in [("reference_path", "Reference frame"), ("path", "Submitted frame")]:
                name = item[key]
                url = h("/asset?" + urlencode({"case": case, "name": name}))
                overlay = "".join(regions) if key == "path" else ""
                caption = " · outlined inspection area" if overlay else ""
                figures.append(f'<figure><a href="{url}" target="_blank" rel="noopener"><img src="{url}" alt="{label} of the vehicle">{overlay}</a><figcaption>{label} · {h(name)}{caption}</figcaption></figure>')
            photo_pair = '<h2>Vehicle photographs</h2><div class="photos">' + "".join(figures) + "</div>"
        cited = set(decision["citations"])
        cards = []
        for ev in bundle["evidence_store"]["evidences"]:
            if ev["evidence_id"] not in cited and ev["source_type"] != "image":
                continue
            detail = source_detail(ev, path, case, assets, pdf)
            cards.append(f'<details id="{h(ev["evidence_id"])}"><summary><span>{h(ev["claim"])}</span><small>{h(ev["source_ref"])}</small></summary>{detail}</details>')
        links = []
        for assertion in decision["assertions"]:
            if assertion["kind"] in {"eligible_amount_eur", "coverage_decision", "route"}:
                refs = [f'<a href="#{h(ref)}">{h(ref)}</a>' for ref in assertion["citations"] if ref.startswith("ev-")]
                links.append(f'<p><strong>{h(assertion["text"])}</strong><br>{" · ".join(refs)}</p>')
        controls = ""
        if case == "CLM-SYN-001":
            controls = f'''<form class="variant"><input type="hidden" name="case" value="{case}"><label>Deductible (EUR)<input type="number" name="deductible" min="0" max="1000000" step=".01" required value="{h(deductible if deductible is not None else 300)}"></label><label>Estimate format<select name="pdf"><option value="0">Text estimate</option><option value="1" {"selected" if pdf else ""}>PDF estimate</option></select></label><button>Recalculate</button></form>'''
        amount = decision["eligible_amount_eur"]
        return Template(Path(__file__).with_name("demo.html").read_text(encoding="utf-8")).substitute(
            cases="".join(f'<option value="{key}" {"selected" if key == case else ""}>{h(label)}</option>' for key, label in CASES.items()),
            case_id=h(decision["claim_id"]), title=h(CASES[case]), controls=controls,
            decision=h(decision["decision"].replace("_", " ").capitalize()), route=h(decision["route"].replace("_", " ").capitalize()),
            amount="Undetermined" if amount is None and decision["decision"] != "not_covered" else ("Inapplicable" if amount is None else f"€{amount:,.2f}"),
            risk=h(decision["fraud_risk"].capitalize()), explanation=h(decision["explanation"]), action=h(decision["review_action"]),
            assertions="".join(links), evidence="".join(cards), count=len(cards), photos=photo_pair)


class Reviewer(BaseHTTPRequestHandler):
    def do_GET(self):
        target = urlsplit(self.path)
        query = parse_qs(target.query)
        try:
            if target.path == "/":
                content = render(query).encode()
                mime = "text/html; charset=utf-8"
            elif target.path == "/asset":
                case, _, pdf = options(query)
                with dossier(case, None, pdf) as (path, selector):
                    file = attachments(path, selector).get(query.get("name", [""])[0])
                    if file is None:
                        self.send_error(404)
                        return
                    content = file.read_bytes()
                    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".pdf": "application/pdf", ".png": "image/png"}[file.suffix.lower()]
            else:
                self.send_error(404)
                return
        except ValueError as exc:
            self.send_error(400, str(exc))
            return
        except OSError:
            self.send_error(500, "A required public fixture is unavailable.")
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Reviewer) as server:
        print(f"VeriClaim reviewer: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
