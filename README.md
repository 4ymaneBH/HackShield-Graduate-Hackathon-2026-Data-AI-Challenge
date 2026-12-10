# VeriClaim by TH3CHNOGEEKS

VeriClaim produces a coverage decision, fraud-review priority, source citations and a draft letter for a fictional motor-insurance claim. A judge can change a policy deductible, open the cited estimate, or compare two photographs of the same panel and see the resulting referral.

## Run locally

Tested with Python 3.13 on Windows. From the repository root, create a virtual environment and install the dependencies. For PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m vericlaim.demo
```

Open the local address printed by the server (default `http://127.0.0.1:8765`). The application reads the supplied files and runs entirely on the local machine. The remaining commands assume the virtual environment is active. On macOS or Linux the interpreter is `.venv/bin/python`.

```powershell
python -m vericlaim run data/synthetic-dataset/claims.json --case CLM-SYN-001
python -m vericlaim run data/sample-claim/claim.json
python -m vericlaim run data/photo-demo/review.json
python -m vericlaim run data/photo-demo/review.json --documents-only
python -m pytest -q
python -m evals.run --output results/local-metrics.json
python -m evals.photo_demo
python -m evals.photo.run
```

The CLI emits a JSON bundle with the decision, letter, evidence store, events and stage timings. To check the arbitration boundary in PowerShell, save only the snapshot and replay it:

```powershell
$bundle = python -m vericlaim run data/synthetic-dataset/claims.json --case CLM-SYN-001 | ConvertFrom-Json
$bundle.evidence_store | ConvertTo-Json -Depth 30 | Set-Content -Encoding utf8 snapshot.json
python -m vericlaim replay snapshot.json
```

## Six-minute demonstration

| Time | What to do | What to verify |
| --- | --- | --- |
| 0–2 min | Open **Parking collision**, select the PDF estimate and inspect the total and policy deductible. Change the deductible from €300 to €500. | The €1,850 quote yields €1,550 and then €1,350. Replaying reads the exported evidence. |
| 2–3 min | Compare **Conflicting estimate** and **Mechanical failure**. | The same dated quote undermines the claimed collision in 003. Its bodywork costs have limited relevance to the engine failure in 004. |
| 3–5 min | Compare **Panel change** and **Panel review**. Open the image evidence. | A matched front-left view supports visible change in one case. The other view shows no measurable change on the quoted panel, so a human must clarify. |
| 5–6 min | Show **Missing estimate**, the degraded-file acceptance test and the baseline report. | Successful form extraction survives the failure. Review, actual costs and known errors are visible. |

## How a decision is produced

1. Intake validates the standalone form or joins a case-pack entry to its policy. The extractors preserve form and policy JSON pointers and estimate field locations. Text-layer PDFs include the page number.
2. The photo specialist registers a supplied reference view to a new image and compares a mapped panel. It records the inspected region, pixel-change measure and quality. A missing reference or poor match yields an insufficient observation. The synthetic SVG illustrations are identified as illustrations.
3. The assessment retrieves sections of the supplied contract relevant to the event, payment, missing evidence or contradictions. Rules implement the five supplied clause wordings. Altered or missing material clauses require review. The scored material conflicts are an estimate preceding a relevant loss, and an amount difference of at least €500 and 25% of the quote. Either reaches the 0.70 fraud-referral threshold. A visual discrepancy requests human clarification.
4. The arbiter consumes the validated EvidenceStore. Each assertion carries typed supporting observations and the applicable clause IDs. The validator recomputes the payout and checks the cited support. A rejected snapshot or output yields an observable error. Valid outcomes include an automatic decision, ordinary review and fraud review. The draft letter is derived from the validated decision.

[EvidenceStore schema](contracts/evidence-store.schema.json) · [Example decision](results/example-decision.json) · [Synthetic contract](data/synthetic-dataset/contracts/auto-policy-synthetic.md)

## Measurements and limits

The frozen form/document baseline matched the expected decision, route and covered amount on all four public cases and 16/16 reserved synthetic cases. It handled 8/16 automatically, with zero wrong outcomes among those eight. All 220 distinct citations across reserved decisions resolved. A separate audit of one selected case found evidential support for 42/44 individual citation uses. Two uses cited the evidence-requirement clause for a low-risk finding. The final implementation drops that clause from low-risk findings and includes a public regression test for the correction. The reported figures are from the original freeze. The test set covers eight synthetic scenario families and one contract.

The photo demo uses a public-domain NHTSA crash-test sequence. Only two observations from this selected event are compared in the public demo. The reference, registration anchor and panel map must be supplied for pixel comparison. Reflections, prior camera movement or occlusion can affect the result. The reader supports labeled, text-layer repair estimates; image-only scans can require review. Fraud scores prioritize investigation. Useful next steps include independent adjuster labeling, broader photo and PDF layouts, and testing actual review workload.

On two observations from a separate 2017 crash test, the frozen photo method matched both expected routes. The document-only run matched one. The two images share a camera and reference. [Separate-event photo evaluation](evals/photo/README.md)

[Evaluation protocol](evals/PROTOCOL.md) · [Measured baseline](evals/BASELINE_REPORT.md) · [Photo comparison](results/photo-demo.json) · [Photo source, license and geometry](data/photo-demo/README.md)

## Submission

The official submission branch is `BRANCH_TH3CHNOGEEKS` in the team's fork. The public report contains the architecture, measured results, evidence examples and limitations. A separate organizer edition includes the team roster and contact details. The PDF generator in `tools/build_report.py` uses ReportLab, an optional report-building dependency. [Technical report](results/VeriClaim-technical-report.pdf) · [Brief](BRIEF.md) · [Evaluator guide](EVALUATOR_GUIDE.md) · [Deliverables](SUBMISSION.md)

To rebuild the public PDF from the archived results, run these commands in the project environment. The fonts and photographs are bundled in the fork.

```powershell
python -m pip install reportlab==5.1.3
python tools/build_report.py --output results/VeriClaim-technical-report.pdf
```
