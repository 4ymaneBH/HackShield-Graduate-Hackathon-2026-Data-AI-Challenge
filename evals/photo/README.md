# Separate crash-event evaluation

Run `python -m evals.photo.run` from the repository root. It verifies the frozen photo method and the three local images by SHA-256 and prints the two routes and their observations. The recorded output is in `results.json`. The runner uses the same public pipeline with photos enabled and disabled.

This exercise uses NHTSA test 10119, a 2017 Honda Ridgeline frontal oblique overlap test. The development demonstration used a different vehicle generation and a different 2006 crash-test event. The film is credited to NHTSA and identified as a U.S. public-domain Department of Transportation work. The source URL, download checksum, source video frame indices, test times and exact crop windows are in `manifest.json`. [Source film and reuse notice](https://commons.wikimedia.org/wiki/File:New_NHTSA_frontal_oblique_overlap_crash_test-2017_Honda_Ridgeline.ogv)

The evaluator chose camera H-7 because it provides a side view of the front hood before and after contact. On the reference frame alone, the operator mapped a front-right hood region and the separate right-front door sticker as a stable alignment anchor. All frames were cropped to the same dimensions around that sticker. Cropping removes the frame counters and compensates for coarse vehicle movement. No simulated damage or embedded labels were added. From visual inspection and frame timing, the evaluator recorded an intact pre-impact profile and a buckled post-impact profile. The frame selections, geometry and labels were saved before scoring. The algorithm and thresholds stayed frozen.

A fictional form and estimate both specify front-right collision damage. Their amounts, dates and policy terms stay fixed. The visual discrepancy calls for a reviewer to identify the affected panel. Its demonstration label does not accuse the claimant of fraud.

| Claim image | Visual finding | Changed pixels in inspected panel | Documents only | Documents and photo |
| --- | --- | ---: | --- | --- |
| Pre-impact, −8 ms | No visible change | 0.6% | Automatic | Human review |
| Post-impact, +126 ms | Visible change consistent with damage | 63.7% | Automatic | Automatic |

The specialist matched both visual labels (2/2), with zero abstentions (0/2). It routed the one discrepancy to review (1/1). The photo pipeline matched both intended routes (2/2), compared with one (1/2) using the documents alone. These two observations share one event and reference. They measure behavior under matched-view crash-test conditions. The evaluator selected and labeled the frames. No separate human labeling panel, random vehicle sample, or field-claim accuracy measurement was available.
