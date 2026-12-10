"""Render the technical report. Pass a local JSON roster for the organizer edition."""

import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph


ROOT = Path(__file__).resolve().parents[1]
INK = colors.HexColor("#172f36")
TEAL = colors.HexColor("#17645b")
MUTED = colors.HexColor("#47646a")
RULE = colors.HexColor("#c5d6d2")
WIDTH, HEIGHT = A4
MARGIN = 46


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class Report:
    def __init__(self, output):
        output.parent.mkdir(parents=True, exist_ok=True)
        self.canvas = Canvas(str(output), pagesize=A4)
        self.canvas.setTitle("TH3CHNOGEEKS | VeriClaim technical report")
        self.canvas.setAuthor("TH3CHNOGEEKS")
        self.body = ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, leading=15.5, textColor=INK)
        self.y = 0

    def heading(self, title):
        c = self.canvas
        c.setFillColor(TEAL)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(MARGIN, HEIGHT-48, "TH3CHNOGEEKS   /   HACKSHIELD 2026")
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 26)
        c.drawString(MARGIN, HEIGHT-95, title)
        self.y = HEIGHT-119

    def paragraph(self, text):
        p = Paragraph(escape(text), self.body)
        _, h = p.wrap(WIDTH-2*MARGIN, HEIGHT)
        self.y -= h
        p.drawOn(self.canvas, MARGIN, self.y)
        self.y -= 10

    def section(self, title):
        self.y -= 9
        self.canvas.setFillColor(TEAL)
        self.canvas.setFont("Helvetica-Bold", 13)
        self.canvas.drawString(MARGIN, self.y, title)
        self.y -= 12

    def row(self, left, right):
        self.canvas.setStrokeColor(RULE)
        self.canvas.line(MARGIN, self.y, WIDTH-MARGIN, self.y)
        self.y -= 17
        self.canvas.setFillColor(INK)
        self.canvas.setFont("Helvetica", 10)
        self.canvas.drawString(MARGIN+3, self.y, left)
        self.canvas.setFont("Helvetica-Bold", 10)
        self.canvas.drawRightString(WIDTH-MARGIN-3, self.y, right)
        self.y -= 10

    def panel(self, case):
        x = MARGIN
        for row in case:
            name, _, bbox = row["source"].partition("#bbox=")
            image = ImageReader(str(ROOT / "data/photo-demo" / name))
            w = 233
            iw, ih = image.getSize()
            h = w*ih/iw
            self.canvas.drawImage(image, x, self.y-h, w, h)
            l, t, r, b = map(float, bbox.split(","))
            self.canvas.setStrokeColor(colors.HexColor("#48edd2"))
            self.canvas.setLineWidth(1.5)
            self.canvas.rect(x+l*w, self.y-b*h, (r-l)*w, (b-t)*h)
            self.canvas.setFillColor(INK)
            self.canvas.setFont("Helvetica-Bold", 10)
            self.canvas.drawString(x, self.y-h-16, f"{100*row['changed_fraction']:.1f}% changed   /   {row['photo_route'].replace('_', ' ')}")
            x += w+23
        self.y -= h+37

    def finish_page(self):
        if self.y < 54:
            raise ValueError(f"Content exceeds page {self.canvas.getPageNumber()}")
        self.canvas.setFillColor(MUTED)
        self.canvas.setFont("Helvetica", 9)
        self.canvas.drawString(MARGIN, 31, "VERICLAIM   /   SYNTHETIC MOTOR CLAIMS")
        self.canvas.drawRightString(WIDTH-MARGIN, 31, str(self.canvas.getPageNumber()))
        self.canvas.showPage()


def build(output, roster=None):
    result = load(ROOT / "results/baseline-metrics.json")
    reserved = result["reserved"]
    photo = load(ROOT / "results/photo-demo.json")
    audit = load(ROOT / "evals/citation-audit.json")["citation_uses_supported"]
    r = Report(output)
    r.heading("VeriClaim technical report")
    r.paragraph("VeriClaim turns a fictional motor claim into a coverage decision, an explainable referral score and a draft settlement letter. A reviewer can inspect the exact form field, estimate line, policy provision or photograph behind a conclusion.")
    if roster:
        r.section("Project team")
        for person in load(roster):
            r.row(person["name"], person["email"])
    r.section("How a claim moves through the system")
    r.paragraph("Intake resolves the policy and validates both supplied claim formats. Form and document specialists record typed values and source locations. A real text-layer PDF is read page by page. Failed and partial extractions remain visible alongside the surviving evidence.")
    r.paragraph("For a matched photograph, a separate specialist registers a stable vehicle feature and compares pixels inside a labeled panel. Its observation contains the region, reference image, confidence and quality. The consistency check can use that observation to request clarification.")
    r.paragraph("The coordinator retrieves applicable sections of the supplied contract, checks dates, amounts and locations, and validates the EvidenceStore schema. The blind arbiter receives only this snapshot. The decision validator reconstructs the expected assertions and checks each citation and the payment arithmetic before producing the letter.")
    r.section("Claim 001 in the demonstration")
    r.row("Repair estimate, total TTC, page 1", "EUR 1,850")
    r.row("Policy deductible under C-05", "EUR 300")
    r.row("Covered collision under C-01, automatic payment", "EUR 1,550")
    r.paragraph("Changing only the deductible to EUR 500 updates the eligible payment to EUR 1,350. The same source links remain inspectable. Case 003 instead routes to fraud review because its estimate predates the incident and the stated costs conflict. Case 004 has an explicit mechanical exclusion. Its unrelated bodywork quote has little bearing on coverage.")
    r.finish_page()
    r.heading("Evidence and evaluation")
    r.paragraph("The baseline was frozen before scoring 16 reserved synthetic cases across eight scenario families. The labels and the evaluation harness are published for reproducibility. All cases use the provided contract. The four public examples are scored separately.")
    r.section("Reserved form and document benchmark")
    for label, key in [("Correct coverage, route and eligible amount", "decision_route_amount_correct"),
                       ("Files handled automatically", "automatic_handling"),
                       ("Wrong outcomes among automated files", "wrong_automatic_outcomes"),
                       ("Review-labeled cases reaching review", "ambiguous_reaching_review"),
                       ("Distinct citations resolving to evidence or clauses", "unique_citations_per_decision_resolved")]:
        v = reserved[key]
        r.row(label, f"{v['count']} / {v['denominator']}")
    r.row("Supporting references in one audited case", f"{audit['count']} / {audit['denominator']}")
    r.section("What the results support")
    r.paragraph("All four public cases matched the expected decision, route and risk. On the reserved set both labeled fraud referrals reached the fraud queue and none of the other 14 were referred there. All 166 present labeled fields matched. Four repair-document failures remained recoverable.")
    r.paragraph("Two citation uses in the one-case audit pointed to the evidence-requirement clause to justify a low-risk finding. The final implementation removes that clause from low-risk findings and tests the fix separately. The frozen audit counts above are preserved. The audit was AI-assisted, with no independent adjuster adjudication.")
    r.section("Latency and operating cost")
    timing = reserved["latency"]
    r.row("Baseline mean / nearest-rank p95", f"{timing['mean_ms']:.3f} ms / {timing['p95_nearest_rank_ms']:.3f} ms")
    r.row("Marginal metered API cost", "USD 0 per claim")
    r.paragraph("Timing covers one in-process call per reserved claim, including file reads and validation. At this sample size p95 is the slowest observation. Interpreter startup, hardware, labor and storage costs were excluded. Fraud scores use fixed, documented weights and are uncalibrated referral priorities.")
    r.finish_page()
    r.heading("What the photograph changes")
    r.paragraph("Two dossiers share the same policy, form and real PDF estimate. Each contains a comparable vehicle view and an independent reference frame. Both would settle automatically on the form and document alone. The outlined region shows the panel inspected by the photo specialist.")
    r.panel(photo)
    r.paragraph("The left image corroborates a visible change in the quoted area. The right image shows no detectable change there. The system holds the payment and asks the reviewer to obtain a closer view and clarify the work. A photo discrepancy carries zero fraud weight.")
    r.section("Scope and limitations")
    r.paragraph("These demonstration frames come from one controlled NHTSA crash test. Comparable framing, a stable reference feature and a panel map are required. Unmatched, blurred or ambiguous views yield an insufficient observation. Changes in lighting, reflections or an obstruction can resemble damage. This method cannot infer accident causation or repair cost.")
    separate = load(ROOT / "evals/photo/results.json")
    r.paragraph(f"With the method frozen, a separate 2017 NHTSA crash event yielded {separate['correct_visual_findings']}/{separate['assessments']} correct visual readings. The document baseline matched {separate['correct_routes_document_only']}/{separate['assessments']} expected routes and the photo pipeline matched {separate['correct_routes_with_photos']}/{separate['assessments']}. The two images share one event and reference. See evals/photo/README.md for the protocol and source.")
    r.paragraph("The document parser reads labeled text-layer estimates. Scanned or unfamiliar layouts require review. The rule implementation covers the five synthetic contract clauses. Independent adjuster labeling, a larger set of signed policy variants, diverse camera views and scanned estimates are the next evaluation priorities.")
    r.section("Reproduction")
    r.paragraph("Install requirements.txt. Run python -m pytest -q, python -m evals.run and python -m evals.photo_demo from the root. Start the local reviewer with python -m vericlaim.demo. The README includes the six-minute live demonstration. The case-level baseline metrics, field-level source audit and image provenance are provided in the fork.")
    r.paragraph("Photo source: NHTSA crash test of the 2006 Honda Ridgeline, public-domain U.S. Department of Transportation footage. See data/photo-demo/README.md for the original source, license and frame selections.")
    r.finish_page()
    r.canvas.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--roster", type=Path, help="local list of name/email objects")
    args = parser.parse_args()
    build(args.output, args.roster)
