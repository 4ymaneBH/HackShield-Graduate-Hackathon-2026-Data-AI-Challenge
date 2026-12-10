# Form and document baseline

The frozen local rules matched the expected coverage, route and covered-claim payment for all four organizer examples and all sixteen reserved synthetic claims. Of the eight reserved files settled automatically, none had a wrong outcome. Two reserved claims warranted fraud investigation, and both reached the fraud queue. These counts come from one small contract-specific sample whose families share input conventions. They do not estimate performance on an insurer’s incoming claims.

| Measure | Official examples | Reserved cases |
| --- | ---: | ---: |
| Correct coverage / cases | 4/4 | 16/16 |
| Correct route / cases | 4/4 | 16/16 |
| Correct risk category / cases | 4/4 | 16/16 |
| Automatic / cases | 2/4 | 8/16 |
| Wrong automatic outcomes / automatic | 0/2 | 0/8 |
| Cases sent to either review queue / cases | 2/4 | 8/16 |
| Labeled review cases reaching either queue | 2/2 | 8/8 |
| Fraud-review precision and recall | 1/1 each | 2/2 each |
| Resolved distinct citations, summed across decisions | 53/53 | 220/220 |
| Issued decisions with missing or unresolved citations | 0/4 | 0/16 |

The reserved route matrix has eight automatic decisions, six ordinary reviews and two fraud referrals on its diagonal. All off-diagonal cells are zero. Precision by route was 8/8, 6/6 and 2/2. Fraud-referral F1 was 1.00 on two positives with zero false referrals and zero missed referrals. With a referral threshold of 0.70, eight assessed claims scored zero and two scored one. Six risks were unknown and excluded from the score distribution.

## Evidence reliability

All 166 present labeled fields matched their exact typed values. This comprises 128 form and policy fields, 13 quote dates, 13 repair locations and 12 totals. No document field was emitted for a missing value. All sixteen snapshots validated, with zero recorded rejected or regenerated decisions in this run.

A seeded source audit inspected 15 assertions against 14 original field, line or clause locations. **42 of 44 individual assertion–citation uses supported the associated assertion.** The two failures referenced the same evidence-requirement clause by its observation ID and original clause ID. Its language does not substantiate a low-risk finding. The zero payment floor used in the audited payout is a stated implementation convention. This audit was performed by the evaluation author with AI assistance and has no second human adjudication. The saved [audit ledger](citation-audit.json) identifies the scoring unit and individual findings.

## Failures, latency and cost

The repair-document stage reported a recoverable failure in four of sixteen cases covering an absent attachment, a missing file, an unreadable estimate and a partially extracted estimate. All four retained the available form and policy observations and requested a legible estimate. The partial estimate retained its date and repair location. Intake, extraction orchestration, assessment and arbitration completed 16/16 times. The standalone sample reached review for missing effective dates. Public CLI regressions also exercised a genuine one-page PDF, an unreadable document, an absent optional image and a changed policy deductible. The absent-image run preserved the form and quote without a visual finding.

In-process mean latency was **21.646 ms** and nearest-rank p95 was **47.334 ms** on Windows AMD64 and Python 3.13.2, over sixteen sequential reserved claims. At this size p95 is the slowest observed claim. The measurement includes file reads and validation and excludes interpreter startup and fixture construction. The local pipeline incurred **USD 0 per claim in metered API charges**. Compute, storage and staff time were unpriced. The baseline invokes no external model.

The baseline does not read photo pixels, infer causation, authenticate a quote or measure actual fraud prevalence. The reserved set includes no visual labels, scanned PDFs or unfamiliar document layouts. The official PDF regression verifies the supplied text-layer example. Risk scores measure rule triggers and have no probability calibration. For the exact scoring protocol, case mix and command, see the [protocol](PROTOCOL.md). The machine-readable [frozen measurements](../results/baseline-metrics.json) include counts, error events, timings, case-level outputs and a source audit.
