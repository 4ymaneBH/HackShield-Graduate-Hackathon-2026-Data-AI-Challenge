<h1 align="center"><img src="docs/assets/vericlaim-banner.webp" width="100%" alt="VeriClaim"></h1>

<p align="center"><strong>Motor insurance decisions you can trace back to the evidence.</strong><br>
HackShield Graduate Hackathon 2026 · Data &amp; AI · Team TH3CHNOGEEKS</p>

<p align="center">
  <a href="https://docs.python.org/3.13/"><img src="docs/assets/tech/python.svg" alt="Python 3.13"></a>
  <a href="https://opencv.org/"><img src="docs/assets/tech/opencv.svg" alt="OpenCV"></a>
  <a href="https://numpy.org/"><img src="docs/assets/tech/numpy.svg" alt="NumPy"></a>
  <a href="https://docs.pytest.org/"><img src="docs/assets/tech/pytest.svg" alt="pytest"></a>
</p>

<p align="center">
  <a href="#run-locally">Run locally</a> ·
  <a href="#six-minute-demonstration">Six-minute demo</a> ·
  <a href="#measurements-and-limits">Results</a> ·
  <a href="results/VeriClaim-technical-report.pdf">Technical report (PDF)</a>
</p>

A driver reports a parking collision. The repair estimate is **€1,850**, the policy deductible is **€300**, and the eligible payment is **€1,550**. VeriClaim shows the estimate line and policy clauses behind that number. Change the deductible to see the payment move, or open the two photo cases to see when a reviewer needs to intervene. [Inspect the actual decision](results/example-decision.json)

## Run locally

Clone the submission branch. The sample dossiers, PDFs and photographs are included. The prototype runs locally without API keys or a model download.

```sh
git clone --branch BRANCH_TH3CHNOGEEKS --single-branch https://github.com/4ymaneBH/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge.git
cd HackShield-Graduate-Hackathon-2026-Data-AI-Challenge
```

**Windows PowerShell** · Tested with Python 3.13.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m vericlaim.demo
```

<details>
<summary><strong>macOS and Linux commands</strong></summary>

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m vericlaim.demo
```

</details>

Open **http://127.0.0.1:8765** and select **Parking collision**. Choose the PDF estimate, change the deductible to **€500**, and click **Recalculate**. The eligible payment drops to **€1,350**.

## What changes when you add a photo?

These two dossiers share the same form, policy and PDF estimate. Documents alone send both to automatic settlement. VeriClaim compares each submitted view against the same pre-impact reference, measuring the front-left panel.

| Folded hood | Intact hood profile |
| --- | --- |
| ![Submitted photo with the hood buckled above the front-left wheel](data/photo-demo/frame-03.jpg) | ![Submitted photo with the hood level above the front-left wheel](data/photo-demo/frame-02.jpg) |
| **68.1%** of inspected pixels changed. The claim stays on the automatic route at **€1,550**. | **0.0%** changed. The payment is held for **human review** and the reviewer requests a closer photo. |

Both photographs come from U.S. public-domain NHTSA crash-test footage. A visual discrepancy adds zero fraud weight. [Photo source and inspection geometry](data/photo-demo/README.md) · [Recorded comparison](results/photo-demo.json)

## How a decision is produced

| Stage | What you can inspect |
| --- | --- |
| **Read the dossier** | Form and policy fields keep their JSON locations. The PDF reader records the page behind an extracted value. The photo reader records the comparison region and quality. A failed read leaves the other sources available. |
| **Check the evidence** | The coordinator retrieves applicable contract clauses and checks dates, amounts and locations. For a relevant collision, a reliable pre-incident quote or an amount discrepancy of at least €500 **and** 25% of the quote can reach the 0.70 fraud-referral threshold. |
| **Make the decision** | The arbiter receives only the validated EvidenceStore. The validator checks citations and recalculates the payout before the system issues a decision and draft letter. The three routes are automatic handling, human review and fraud review. |

[EvidenceStore schema](contracts/evidence-store.schema.json) · [Five-clause synthetic policy](data/synthetic-dataset/contracts/auto-policy-synthetic.md) · [Acceptance tests](tests/acceptance/test_judge_cli.py)

## Six-minute demonstration

| Time | What to show |
| --- | --- |
| **0–2 min** | Open **Parking collision**. Trace the PDF total and deductible to the €1,550 payment. Raise the deductible to €500, then open the calculation's citations. |
| **2–3 min** | Compare **Conflicting estimate** and **Mechanical failure**. In case 003, show the CLI's `fraud_score` and `fraud_signals`. The early quote and conflicting cost trigger a referral. In 004, the mechanical exclusion determines coverage. |
| **3–5 min** | Switch between **Panel change** and **Panel review**. Open the NHTSA images, point out the inspection region and show which photograph holds the payment. |
| **5–6 min** | Open **Missing estimate**. Show the surviving form evidence, the missing document and the next action. Close with the reserved-case results and the citation audit below. |

<details>
<summary><strong>CLI commands and evidence-only replay</strong></summary>

Run these commands with the project environment active, or replace `python` with the virtual environment's interpreter from the quickstart. The CLI emits the decision, letter, evidence, events and timings as JSON.

```sh
python -m vericlaim run data/synthetic-dataset/claims.json --case CLM-SYN-003
python -m vericlaim run data/sample-claim/claim.json
python -m vericlaim run data/photo-demo/review.json --documents-only
python -m vericlaim run data/photo-demo/review.json
```

To replay case 001 in PowerShell, export only the EvidenceStore. The replay command reads that snapshot.

```powershell
$bundle = python -m vericlaim run data/synthetic-dataset/claims.json --case CLM-SYN-001 | ConvertFrom-Json
$bundle.evidence_store | ConvertTo-Json -Depth 30 | Set-Content -Encoding utf8 snapshot.json
python -m vericlaim replay snapshot.json
```

</details>

## Measurements and limits

The frozen form-and-document baseline used four official examples and 16 reserved synthetic claims across eight scenario families. All used the same contract.

| Measure | Recorded result |
| --- | --- |
| Coverage, route and eligible amount all matched | **4/4** official and **16/16** reserved |
| Reserved claims handled automatically | **8/16**, with **0/8** wrong automatic outcomes |
| Reserved fraud referrals | **2/2** identified, zero false referrals |
| Evidence and citations | **166/166** labeled fields matched. **220/220** distinct citation IDs resolved across the reserved decisions. |
| Runtime and cost | **21.646 ms** mean, **47.334 ms** p95 per reserved claim, in process. **USD 0** in metered API calls. Hardware, storage and labor were excluded. |

**Did the citations support the conclusion?** In one AI-assisted source audit, **42/44** citation uses supported their assertion. Two pointed to an evidence-requirement clause for a low-risk finding. The fix has a regression test. The table preserves the original baseline. [Audit ledger](evals/citation-audit.json) · [Full measurements](evals/BASELINE_REPORT.md)

**How far do the results generalize?** On a separate 2017 crash event, adding photos improved the expected routes from **1/2 to 2/2**. Both views share one vehicle and reference. The reader needs a comparable camera view, scanned estimates may require human review, and the fraud score is an uncalibrated referral priority. Independent adjuster labels and more diverse photos and documents would test those limits. [Photo evaluation](evals/photo/README.md) · [Evaluation protocol](evals/PROTOCOL.md)

Run the tests and reproduce the measurements in the project environment.

```sh
python -m pytest -q
python -m evals.run --output results/local-metrics.json
python -m evals.photo_demo
python -m evals.photo.run
```

## Submission

Team **TH3CHNOGEEKS** submits from `BRANCH_TH3CHNOGEEKS` in this fork. The public PDF includes the architecture, worked decision, evaluation and limitations. The organizer edition also includes the team contacts. [Technical report](results/VeriClaim-technical-report.pdf) · [Submission checklist](SUBMISSION.md) · [Challenge brief](BRIEF.md) · [Evaluator guide](EVALUATOR_GUIDE.md)

<details>
<summary><strong>Rebuild the public report</strong></summary>

The report uses the archived results, bundled fonts and photographs. Install its optional build dependency in the project environment.

```sh
python -m pip install reportlab==5.1.3
python tools/build_report.py --output results/VeriClaim-technical-report.pdf
```

</details>
