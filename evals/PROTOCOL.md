# Reserved evaluation

The evaluation author wrote the inputs and labels in `reserved/` from the organizer's source contract before running any new pipeline. Public development uses the four organizer examples, their acceptance perturbations and the standalone sample. Keep all sixteen reserved cases out of implementation, prompts, thresholds and public tests. Run the reserved set after the implementation freeze. A subsequent change informed by this run makes further runs on this set regression measurements. Labels are available for reproducibility, so this is a cooperative holdout, not a protected challenge.

The first two digits identify a pair of related cases. Each family stays entirely in this split. The families test currency precision, a deductible absorbing a loss, absent documents, unreadable or partially extracted documents, substantially conflicting estimates, a mechanical exclusion with an incidental bodywork quote, named perils for which the supplied contract lacks adjudication terms, and inclusive policy boundary dates. Cases share the official contract and French estimate vocabulary. They do not come from an external population. The two material discrepancies warrant investigation and carry no finding of proven fraud. For the two unsupported perils the expected risk is unknown because the available sources cannot establish the claimed loss. No measured rate estimates real-world performance.

Input columns are claim ID, incident date/type/description, declared EUR, deductible EUR, policy coverage, and repair document. A document triple contains date, total EUR and zone. A null total means the line is absent. Other document states are specified literally. The input builder receives no label argument. Labels separately record claim ID, coverage conclusion, route, fraud-risk category and eligible amount when covered. Negative payouts are clamped to zero. Labels were set by one evaluation author, independently of model outputs. There was no second adjuster adjudication.

Measure exact coverage and route, amount for covered claims, referral performance and field matches. Errors count against end-to-end metrics. Report predicted and true route denominators and reserve score distributions for cases with known predicted risk. Measure elapsed wall time around a single in-process pipeline invocation per case, including file reads and validation, excluding fixture creation, interpreter startup and evaluation. Use nearest-rank p95. Report API marginal cost separately from unmeasured hardware and labor costs. Audit all cited source references in one seeded draw against raw data, retrieved passages and their specific assertions. Keep the human source audit distinct from machine checks. Photograph outcomes, when available, require a separately described paired evaluation.

## Reproduction

Run from the repository root after installing the project dependencies.

```powershell
python -m pytest -q tests/acceptance tests/test_decision.py
python -m evals.run --public-only --output evals/public-baseline.json
python -m evals.run --output evals/measured.json
```

The first two commands use only public development examples. The last command reads the reserved set. Omitting the output path prints the complete report. Results identify the Python version, operating system and SHA-256 of the runtime Python sources, contract and schema. Timing varies by machine, background load and cache state. The data contains neither client records nor external photos.

## Reading the measures

- End-to-end correctness requires the labeled coverage, route and, for a covered claim, exact payable amount. Risk accuracy is reported separately. Automatic outcome errors use the number of automatically handled cases as their denominator. The review rate includes both review queues. Ambiguity counts cases labeled for either queue.
- The confusion matrix uses true routes as rows and predictions as columns. Fraud referral compares the fraud queue with all other outputs. Wrong fraud referrals and missed fraud referrals are individually listed. F1 is computed as twice the true positives divided by the sum of predicted and labeled referral counts. A metric with a zero denominator has a null rate.
- Field scoring requires exactly one matching typed value per expected field. A missing field and a disagreement both fail. Output values for document fields absent from the source are listed separately. Citation resolution checks each distinct top-level reference per decision against observation IDs and retrieved clause IDs. Resolution alone leaves semantic support unmeasured.
- Stage exposures count one claim per timed stage or emitted component event. Errors count a claim once per stage even if several fields failed. A recoverable component failure may still yield a successful final referral. The report lists the retained fields and requested action for those cases. A pipeline exception appears in its own column. Rejections and regenerations count explicit pipeline events.
- The human-readable source audit records one seeded case, the assertion-level citation uses and the sources reviewed. The bench attaches the adjudication only when its saved fingerprint matches the complete sampled assertions and source evidence. There is no claim of inter-rater reliability or universal citation support.
