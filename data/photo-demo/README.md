# Photographic evidence example

The three JPEGs show one 2006 Honda Ridgeline in NHTSA's controlled frontal barrier test. The camera faces the left side of the vehicle. Its hood and left front fender are visible in the inspected region. The middle and final images depict different physical states in the same filmed impact sequence. The insurance forms and repair amount are fictional.

| File | Source video frame, zero-based | Camera 02 frame | Crop in the original 1280×720 image (left, top, width, height) | Visual reading |
| --- | ---: | ---: | --- | --- |
| frame-01.jpg | 311 | −19 | 486, 271, 330, 154 | Intact hood profile before impact. Used as the reference. |
| frame-02.jpg | 314 | −10 | 472, 271, 330, 154 | A separate pre-impact frame shows the same intact profile. |
| frame-03.jpg | 355 | +110 | 381, 259, 330, 154 | The hood has folded upward above the left front wheel. |

The matching crops compensate for coarse vehicle movement and exclude the video captions, timecodes and frame numbers. Each crop was exported to JPEG at quality 94 using OpenCV. All vehicle pixels in the images come from the source film. No damage was painted or generated. The source is NHTSA, dated April 14, 2005. The file page identifies the film as a U.S. Department of Transportation work in the U.S. public domain. [Source film and reuse notice](https://commons.wikimedia.org/wiki/File:NHTSA_Crash_Test_of_the_2006_Honda_Ridgeline.ogv)

## Input and interpretation

Copy the fields from `geometry.json` into the typed image attachment and add its relative `path`. Normalized rectangles contain left, top, right and bottom coordinates, with zero at the upper-left. The panel map records which area of the reference frame the operator inspected. The stable detail on the driver's door provides a separate registration anchor. A slight crop translation is allowed. The supplied panel names describe the view geometry and do not encode a damage label.

The specialist compares grayscale pixels after registering the stable anchor. It requires a correlation of at least 0.80, translation no greater than 8% along each axis, and a median exposure change no greater than 24 grayscale levels in the anchor. In a sharp, adequately sized panel, a pixel change greater than 32 levels counts toward the changed fraction. A fraction of at least 20% with a connected component covering at least 10% of the panel records material change. A fraction through 4% records no visible change. Intermediate results, duplicate images, unsupported SVGs, unusable photos and missing reference geometry produce an insufficient observation. Bounding boxes refer to the inspected area in the submitted photo.

With the same form and quote, supplying the post-impact photo supports the reported front-left change. Supplying the separate pre-impact photo produces a visual discrepancy for a human to clarify. The frames are a public demonstration selected for their visible differences. They are one event and provide no held-out estimate of photo accuracy. This method relies on an accurately mapped same-vehicle reference and cannot authenticate the reference, distinguish impact damage from a reflection or obstruction, diagnose minor damage, or inspect unseen panels. A single ordinary claim photograph without this reference stays inconclusive.
