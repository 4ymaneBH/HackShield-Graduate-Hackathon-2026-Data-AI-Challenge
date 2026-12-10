"""Build VeriClaim's four-page technical report from the published evaluation artifacts."""

import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageOps
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph


ROOT = Path(__file__).resolve().parents[1]
PHOTOS = ROOT / "data/photo-demo"
FORK = "https://github.com/4ymaneBH/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge"
BRANCH = FORK + "/tree/BRANCH_TH3CHNOGEEKS"
W, H = A4
LEFT, RIGHT = 42, W - 42
INK, GRAY, RULE = "#1c1c1c", "#56565c", "#d2d2d2"
WHITE, PAPER, VIOLET = "#ffffff", "#f4f4f4", "#4a38f5"
SERIF, LIGHT, BODY, MEDIUM, MONO = "Aleo", "Host Light", "Host", "Host Medium", "Azeret"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def register_fonts():
    files = {SERIF: "Aleo-Light", LIGHT: "HostGrotesk-Light", BODY: "HostGrotesk-Regular",
             MEDIUM: "HostGrotesk-Medium", MONO: "AzeretMono-Regular"}
    for name, file in files.items():
        pdfmetrics.registerFont(TTFont(name, str(ROOT / "tools/report_fonts" / (file + ".ttf"))))


def euros(amount):
    return f"€{amount:,.0f}"


def ratio(metric):
    return f"{metric['count']}/{metric['denominator']}"


class Page:
    """A4 drawing surface. All layout coordinates are in points from the top left."""

    def __init__(self, output):
        output.parent.mkdir(parents=True, exist_ok=True)
        self.c = Canvas(str(output), pagesize=A4, pageCompression=1, invariant=1)
        self.c.setTitle("VeriClaim | Motor insurance claims | Technical report")
        self.c.setAuthor("TH3CHNOGEEKS")
        self.c.setSubject("HackShield 2026 Data & AI challenge")
        self.c.setViewerPreference("DisplayDocTitle", "true")

    def text(self, x, baseline, value, font=BODY, size=11, color=INK, align="left"):
        self.c.setFillColor(HexColor(color))
        self.c.setFont(font, size)
        draw = {"left": self.c.drawString, "right": self.c.drawRightString,
                "center": self.c.drawCentredString}
        draw[align](x, H - baseline, value)

    def mixed(self, x, baseline, first, last, size, color=INK, centered=False):
        a = pdfmetrics.stringWidth(first, SERIF, size)
        b = pdfmetrics.stringWidth(last, LIGHT, size)
        if centered:
            x -= (a + b) / 2
        self.text(x, baseline, first, SERIF, size, color)
        self.text(x + a, baseline, last, LIGHT, size, color)

    def copy(self, x, top, width, bottom, value, size=11, leading=15.5, color=INK):
        style = ParagraphStyle("copy", fontName=BODY, fontSize=size, leading=leading,
                               textColor=HexColor(color), splitLongWords=0)
        block = Paragraph(escape(value), style)
        _, height = block.wrap(width, H)
        if top + height > bottom + 0.01:
            raise ValueError(f"Text exceeds its frame on page {self.c.getPageNumber()}: {value}")
        block.drawOn(self.c, x, H - top - height)

    def line(self, x1, y, x2, color=RULE, weight=0.6):
        self.c.setStrokeColor(HexColor(color))
        self.c.setLineWidth(weight)
        self.c.line(x1, H - y, x2, H - y)

    def rect(self, x, top, w, h, fill, radius=0):
        self.c.setFillColor(HexColor(fill))
        self.c.roundRect(x, H - top - h, w, h, radius, fill=1, stroke=0)

    def url(self, x, baseline, label, url, color=VIOLET):
        self.text(x, baseline, label, MEDIUM, 10, color)
        width = pdfmetrics.stringWidth(label, MEDIUM, 10)
        self.line(x, baseline + 2, x + width, color, 0.4)
        self.c.linkURL(url, (x, H-baseline-3, x+width, H-baseline+10), relative=0)

    def start(self, key, title, dark=False):
        self.c.bookmarkPage(key)
        self.c.addOutlineEntry(title, key)
        self.rect(0, 0, W, H, INK if dark else WHITE)
        tint = "#b7afff" if dark else VIOLET
        for off, width in [(0, 12), (3, 18), (6, 14), (9, 9)]:
            self.line(LEFT, 31 + off, LEFT + width, tint, 1.3)
        ink = WHITE if dark else INK
        self.text(LEFT + 26, 39, "TH3CHNOGEEKS", MONO, 8, ink)
        self.text(RIGHT, 39, "HACKSHIELD 2026  /  DATA & AI", MONO, 8, ink, "right")
        self.line(LEFT, 53, RIGHT, "#58585b" if dark else RULE)

    def finish(self, section):
        self.line(LEFT, 795, RIGHT)
        self.text(LEFT, 814, "VERICLAIM   /   " + section.upper(), MONO, 8, GRAY)
        self.text(RIGHT, 814, f"{self.c.getPageNumber():02d} / 04", MONO, 8, GRAY, "right")
        self.c.showPage()


def halftone(page, x, top, width):
    """Represent the reference vehicle with variable-width horizontal ink marks."""
    cols = 108
    with Image.open(PHOTOS / "frame-01.jpg") as original:
        gray = ImageOps.autocontrast(original.convert("L"), cutoff=1)
        height = width * original.height / original.width
        rows = round(cols * original.height / original.width)
        pixels = gray.resize((cols, rows), Image.Resampling.LANCZOS).load()
    dx, dy = width / cols, height / rows
    # Each tone has its own stroke thickness. Clear areas remain the paper color.
    paths = [page.c.beginPath() for _ in range(6)]
    for row in range(rows):
        for col in range(cols):
            tone = (255 - pixels[col, row]) / 255
            if tone < 0.10:
                continue
            index = min(5, int(tone * 6))
            x0 = x + col * dx + dx / 2
            y0 = H - top - (row + 0.5) * dy
            half = dx * (0.16 + 0.34 * tone)
            paths[index].moveTo(x0 - half, y0)
            paths[index].lineTo(x0 + half, y0)
    page.c.setStrokeColor(HexColor(VIOLET))
    for n, path in enumerate(paths):
        page.c.setLineWidth(dy * (0.13 + n * 0.105))
        page.c.drawPath(path)


def cover(p, decision, people):
    p.start("overview", "The decision")
    p.text(W/2, 100, "MOTOR INSURANCE   /   TECHNICAL REPORT", MONO, 9, VIOLET, "center")
    p.mixed(W/2, 187, "Veri", "Claim", 87, centered=True)
    p.text(W/2, 224, "How much should this claim pay?", LIGHT, 22, align="center")
    p.text(W/2, 250, "A worked settlement, its sources and the photograph that can send it to review.",
           BODY, 11, GRAY, "center")

    p.rect(0, 292, W, 267, PAPER)
    art_x = 310
    p.text(art_x, 341, "FRONT-LEFT REFERENCE VIEW", MONO, 8, GRAY)
    halftone(p, art_x, 353, W - art_x)
    p.text(art_x, 510, "2006 HONDA RIDGELINE", MONO, 8, GRAY)
    p.rect(LEFT + 2, 317, 256, 215, "#dedee0", 6)
    p.rect(LEFT, 314, 256, 215, WHITE, 6)
    x, end = LEFT + 17, LEFT + 239
    p.text(x, 337, decision["claim_id"], MONO, 8, VIOLET)
    status = f"{decision['coverage_decision']}  /  {decision['fraud_risk']} risk"
    p.text(end, 337, status.upper(), MONO, 8, GRAY, "right")
    p.line(x, 348, end)
    facts = {a["kind"]: a["value"] for a in decision["assertions"]}
    p.text(x, 379, "Repair estimate", BODY, 11)
    p.text(end, 379, euros(facts["quote_amount_eur"]), MEDIUM, 13, align="right")
    p.text(x, 404, "Policy deductible", BODY, 11)
    p.text(end, 404, "−" + euros(facts["deductible_eur"]), MEDIUM, 13, align="right")
    p.line(x, 419, end)
    p.text(x, 445, "ELIGIBLE PAYMENT", MONO, 8, GRAY)
    p.text(x-1, 491, euros(decision["eligible_amount_eur"]), LIGHT, 45)
    p.text(x, 514, "C-01  /  C-05     AUTOMATIC ROUTE", MONO, 8, VIOLET)
    p.text(RIGHT, 575, "NHTSA crash-test film · U.S. Department of Transportation, public domain.",
           BODY, 8.5, GRAY, "right")

    p.text(LEFT, 618, "The review file", SERIF, 24)
    p.copy(LEFT, 633, 267, 704, "VeriClaim reads a claim form, repair estimate and policy. A matched photo can corroborate the repair or trigger review. Each decision includes sources, a fraud referral priority and a draft claimant letter.")
    for y, n, label, target in [(631, "02", "How the decision is made", "method"),
                                (661, "03", "What the benchmark found", "results"),
                                (691, "04", "When a photo changes the route", "photos")]:
        left = 332
        p.line(left, y - 15, RIGHT)
        p.text(left, y, n, MONO, 8, VIOLET)
        p.text(left + 24, y, label, MEDIUM, 10)
        p.c.linkRect("", target, (left, H-y-4, RIGHT, H-y+13), thickness=0)
    p.line(LEFT, 720, RIGHT)
    p.text(LEFT, 741, "PROJECT TEAM", MONO, 8, GRAY)
    if people:
        for i, person in enumerate(people):
            x = LEFT + i * 258
            p.text(x, 761, person["name"], MEDIUM, 12)
            p.text(x, 778, person["email"], BODY, 10, GRAY)
    else:
        p.text(LEFT, 764, "TH3CHNOGEEKS", MEDIUM, 13)
        p.url(332, 764, "Open the team submission branch", BRANCH)
    p.finish("Technical report")


def method(p):
    p.start("method", "How the decision is made")
    p.mixed(LEFT, 132, "From claim ", "to decision", 39)
    p.copy(LEFT, 153, 490, 199, "A reviewer can trace a settlement from the letter back to the clause, form field or estimate line that authorized it.", size=13, leading=18)
    rows = [
        (215, "01 / INTAKE", "Record what each source says",
         "Form and policy values retain their JSON locations. The estimate reader records the amount, date, repair area and source page in a text-layer PDF. A photo reader compares a mapped panel against a registered reference view. Failed reads remain visible."),
        (318, "02 / ASSESSMENT", "Check agreement and retrieve clauses",
         "The coordinator checks dates, amounts and locations, retrieves the applicable contract clauses and validates the EvidenceStore. It passes this snapshot to the arbiter, which has no access to the original files."),
        (416, "03 / ARBITRATION", "Validate the payment and its citations",
         "The arbiter issues a coverage finding, risk priority and route. A validator reconstructs expected assertions, resolves citations and checks the arithmetic before producing the claimant letter."),
    ]
    for y, tag, title, body in rows:
        p.line(LEFT, y, RIGHT)
        p.text(LEFT, y + 22, tag, MONO, 8, VIOLET)
        p.text(181, y + 23, title, MEDIUM, 15)
        p.copy(181, y + 33, RIGHT-181, y + 97, body, 10.5, 14.5)
    p.rect(LEFT, 518, RIGHT-LEFT, 114, PAPER)
    p.text(LEFT+15, 541, "SOURCE TRACE   /   PARKING COLLISION, PDF DEMO", MONO, 8, VIOLET)
    for y, caption, source in [(566, "€1,850  ·  Estimate total, page 1", "ev-document-2-quote-amount-eur"),
                               (588, "€300  ·  Policy deductible", "ev-policy-deductible-eur"),
                               (610, "Coverage and settlement terms", "C-01   /   C-05")]:
        p.text(LEFT+15, y, caption, BODY, 11)
        p.text(314, y, source, MONO, 8.3)
    p.text(LEFT, 675, "Change one input", SERIF, 23)
    p.copy(LEFT, 689, 234, 781, "Set the deductible to €500 in the demo. The estimate stays at €1,850 and the eligible payment falls to €1,350. The CLI can also replay an exported evidence snapshot.")
    p.text(316, 675, "Read the context", SERIF, 23)
    p.copy(316, 689, RIGHT-316, 781, "In case 003, an early estimate and a cost mismatch trigger fraud review. In case 004, the claim describes an excluded mechanical failure. The same bodywork quote carries little weight.")
    p.finish("Architecture & evidence")


def benchmark(p, metrics, audit):
    p.start("results", "What the benchmark found")
    p.mixed(LEFT, 132, "The benchmark ", "results", 39)
    r = metrics["reserved"]
    p.copy(LEFT, 153, 505, 201, "The form-and-document baseline was frozen before scoring. The reserved set spans eight synthetic scenario families under one contract.", size=13, leading=18)
    p.rect(LEFT, 211, RIGHT-LEFT, 111, PAPER)
    p.text(LEFT+15, 284, ratio(r["decision_route_amount_correct"]), LIGHT, 54)
    p.text(247, 247, "Reserved decisions matched", MEDIUM, 17)
    public = metrics["public"]["decision_route_amount_correct"]
    p.copy(247, 259, 281, 310, f"Each match required the expected coverage decision, route and eligible amount. The same check passed on {ratio(public)} public examples.")
    p.text(LEFT, 358, "Measure", MEDIUM, 13)
    p.text(RIGHT, 358, "FROZEN RESULT", MONO, 8, GRAY, "right")
    failures = r["stage_claim_failures_over_exposures"]["repair_document"]
    rows = [
        ("Claims handled automatically", ratio(r["automatic_handling"])),
        ("Wrong outcomes among automatic decisions", ratio(r["wrong_automatic_outcomes"])),
        ("Review-labeled cases sent to review", ratio(r["ambiguous_reaching_review"])),
        ("Labeled fraud referrals identified", ratio(r["fraud_referral"]["recall"])
         + f"  ·  {len(r['fraud_referral']['false_positives'])} false referrals"),
        ("Present labeled fields extracted correctly", ratio(r["extraction"]["exact"])),
        ("Distinct citation IDs resolved within each decision¹", ratio(r["unique_citations_per_decision_resolved"])),
        ("Citation uses supporting the assertion in one audited case¹", ratio(audit["citation_uses_supported"])),
        ("Claims processed despite a repair-document failure", f"{failures['count']} cases"),
    ]
    for i, (label, value) in enumerate(rows):
        y = 371 + 24*i
        p.line(LEFT, y, RIGHT)
        p.text(LEFT, y+17, label, BODY, 10.8)
        p.text(RIGHT, y+17, value, MEDIUM, 12, align="right")
    p.line(LEFT, 563, RIGHT)
    p.copy(LEFT, 578, RIGHT-LEFT, 635, "¹ A resolving link can still point to the wrong clause. The AI-assisted audit found two uses of C-03 that did not support a low-risk finding. A regression test covers the correction. The table preserves the original score. An independent adjuster has yet to assess the citations.", 10.5, 14.5)
    timing = r["latency"]
    p.text(LEFT, 671, "Time per claim", SERIF, 22)
    p.text(315, 671, "Metered API cost", SERIF, 22)
    p.text(LEFT, 697, f"{timing['mean_ms']:.3f} ms mean  /  {timing['p95_nearest_rank_ms']:.3f} ms p95", MEDIUM, 12)
    p.text(315, 697, f"USD {metrics['cost_per_claim']['marginal_external_api_usd']} per claim", MEDIUM, 12)
    p.copy(LEFT, 710, 235, 777, "One in-process run per reserved case includes file reads and validation. Startup is excluded. With 16 observations, p95 is the slowest run.", 10.5, 14.5)
    p.copy(315, 710, RIGHT-315, 777, "Local rules require no metered model calls. Compute, storage and operator time are outside this figure. Referral scores are uncalibrated.", 10.5, 14.5)
    p.finish("Validation & performance")


def photo_panel(p, x, top, width, case, heading):
    filename, bbox = case["source"].split("#bbox=")
    path = PHOTOS / filename
    with Image.open(path) as img:
        height = width * img.height / img.width
    p.c.drawImage(str(path), x, H-top-height, width, height)
    left, upper, right, lower = map(float, bbox.split(","))
    area = (x + width*left, H-top-height*lower, width*(right-left), height*(lower-upper))
    for color, weight in [(WHITE, 2.7), (VIOLET, 1.25)]:
        p.c.setStrokeColor(HexColor(color))
        p.c.setLineWidth(weight)
        p.c.rect(*area, stroke=1, fill=0)
    y = top + height
    p.text(x, y+20, heading, MONO, 8.3, "#c4bdff")
    p.text(x, y+47, f"{case['changed_fraction']:.1%} of pixels changed", LIGHT, 18.5, WHITE)
    payout = case["photo_eligible_eur"]
    route = case["photo_route"].replace("_", " ").capitalize()
    p.text(x, y+67, route + ("  ·  " + euros(payout) if payout is not None else "  ·  payment held"),
           BODY, 11, WHITE)


def photos(p, data, separate):
    p.start("photos", "When a photo changes the route", dark=True)
    p.mixed(LEFT, 132, "When a photo ", "changes the route", 32, WHITE)
    p.copy(LEFT, 152, 501, 208, "Two dossiers use the same form, policy and PDF estimate. Both qualify for €1,550 on the documents alone. The outlined front-left panel is compared with a pre-impact reference.", 12.5, 17.5, WHITE)
    panel_width = (RIGHT-LEFT-18)/2
    photo_panel(p, LEFT, 225, panel_width, data[0], "FOLDED HOOD")
    photo_panel(p, LEFT+panel_width+18, 225, panel_width, data[1], "INTACT PROFILE")
    p.line(LEFT, 429, RIGHT, "#616166")
    p.copy(LEFT, 444, RIGHT-LEFT, 498, "The intact view prompts a request for a closer photograph and clarification of the repair. The discrepancy carries zero fraud weight. Lighting and obstructions can mimic damage. An unmatched or blurred view yields insufficient evidence.", 11, 15, WHITE)
    # The stepped edge marks the switch from this event to independent validation.
    c = p.c
    path = c.beginPath()
    path.moveTo(0, H-513)
    for x, y in [(201, 513), (217, 529), (W, 529), (W, H), (0, H)]:
        path.lineTo(x, H-y)
    path.close()
    c.setFillColor(HexColor(WHITE))
    c.drawPath(path, fill=1, stroke=0)
    p.text(LEFT, 565, "A second crash test", SERIF, 22)
    total = separate["assessments"]
    p.copy(LEFT, 578, RIGHT-LEFT, 646, f"On a separate 2017 NHTSA event, the frozen method read {separate['correct_visual_findings']}/{total} panels correctly. Documents alone matched {separate['correct_routes_document_only']}/{total} expected routes. Adding photos matched {separate['correct_routes_with_photos']}/{total}. The two observations share one event. Broader validation needs independent adjuster labels, varied camera views, scanned estimates and additional policies.", 10.5, 14.5)
    p.line(LEFT, 651, RIGHT)
    p.text(LEFT, 677, "Reproduce the demo", SERIF, 20)
    p.text(322, 677, "Evidence & limits", SERIF, 20)
    for i, command in enumerate(["python -m pip install -r requirements.txt", "python -m vericlaim.demo",
                                 "python -m pytest -q", "python -m evals.run", "python -m evals.photo.run"]):
        p.text(LEFT, 697+i*14, command, MONO, 8.4)
    p.copy(322, 686, RIGHT-322, 735, "Five synthetic clauses and labeled text PDFs. Scans and unfamiliar layouts require review.", 10.2, 14)
    p.url(322, 739, "Crash footage and frame selection", BRANCH + "/data/photo-demo")
    p.url(322, 757, "Held-out photo protocol", BRANCH + "/evals/photo")
    p.url(LEFT, 780, "Team fork and six-minute walkthrough", BRANCH + "#six-minute-demonstration")
    p.finish("Photographic evidence")


def build(output, roster=None):
    register_fonts()
    people = load(roster) if roster else []
    p = Page(output)
    cover(p, load(ROOT / "results/example-decision.json"), people)
    method(p)
    benchmark(p, load(ROOT / "results/baseline-metrics.json"), load(ROOT / "evals/citation-audit.json"))
    photos(p, load(ROOT / "results/photo-demo.json"), load(ROOT / "evals/photo/results.json"))
    p.c.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--roster", type=Path, help="local JSON list of the two team members and their emails")
    args = parser.parse_args()
    build(args.output, args.roster)
