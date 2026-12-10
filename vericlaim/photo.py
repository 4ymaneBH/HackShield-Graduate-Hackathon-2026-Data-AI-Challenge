"""Compare coarsely aligned inspection views against an operator-supplied reference."""

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps


def _read(path):
    with Image.open(path, formats=("JPEG", "PNG", "WEBP", "BMP", "TIFF")) as image:
        if image.width * image.height > 16_000_000 or min(image.size) < 96:
            raise ValueError("Unsupported photo dimensions.")
        image = ImageOps.exif_transpose(image).convert("L")
        image.thumbnail((900, 900), Image.Resampling.LANCZOS)
        return np.asarray(image)


def _pixels(box, width, height):
    return tuple(round(i * d) for i, d in zip(box, (width, height, width, height)))


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _align(before, current, anchor):
    height, width = before.shape
    x0, y0, x1, y1 = _pixels(anchor, width, height)
    patch = before[y0:y1, x0:x1]
    if min(patch.shape) < 18 or patch.std() < 10:
        raise ValueError("Registration anchor is too small or lacks detail.")
    offsets = cv2.matchTemplate(current, patch, cv2.TM_CCOEFF_NORMED)
    _, score, _, (x, y) = cv2.minMaxLoc(offsets)
    dx, dy = x - x0, y - y0
    if score < 0.80 or abs(dx) > width * 0.08 or abs(dy) > height * 0.08:
        raise ValueError("The stable vehicle detail could not register these two views.")
    target = current[y:y + patch.shape[0], x:x + patch.shape[1]]
    shift = float(np.median(target.astype(float) - patch))
    if abs(shift) > 24:
        raise ValueError("Exposure differs too much for a panel comparison.")
    return dx, dy, shift, round(score, 3)


def _compare_region(before, current, zone, panel, registration):
    height, width = before.shape
    dx, dy, shift, score = registration
    x0, y0, x1, y1 = _pixels(panel, width, height)
    left, top, right, bottom = x0 + dx, y0 + dy, x1 + dx, y1 + dy
    if min(right-left, bottom-top) < 24 or left < 0 or top < 0 or right > width or bottom > height:
        raise ValueError("Inspected panel is too small or outside the registered view.")
    reference = before[y0:y1, x0:x1]
    photo = current[top:bottom, left:right]
    if min(cv2.Laplacian(region, cv2.CV_64F).var() for region in (reference, photo)) < 10:
        raise ValueError("Inspected panel lacks resolvable detail.")
    delta = cv2.GaussianBlur(photo, (5, 5), 0).astype(float) - cv2.GaussianBlur(reference, (5, 5), 0)
    mask = np.uint8(np.abs(delta - shift) > 32)
    components, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    largest = int(stats[1:, cv2.CC_STAT_AREA].max()) if components > 1 else 0
    fraction = float(mask.mean())
    measurements = {"changed_fraction": round(fraction, 3), "anchor_correlation": score}
    if fraction >= 0.20 and largest / mask.size >= 0.10:
        status = "damage_detected"
        reason = "A localized appearance change is consistent with visible damage in the inspected panel."
    elif fraction <= 0.04:
        status = "no_visible_change"
        reason = "No material appearance change is visible in the inspected panel."
    else:
        raise ValueError("Panel differences are inconclusive.")
    return {"status": status, "quality": "usable", "zone": zone, "reason": reason,
            "bbox": [round(v / size, 5) for v, size in zip((left, top, right, bottom), (width, height, width, height))],
            **measurements}


def _insufficient(reason, zone=None):
    return {"status": "insufficient", "quality": "insufficient", "zone": zone, "bbox": None, "reason": reason}


def _inspect(attachment):
    path = Path(attachment["path"])
    if path.suffix.lower() == ".svg":
        return [_insufficient("Starter illustration excluded from photographic comparison.")]
    try:
        current = _read(path)
        if not all(attachment.get(k) for k in ("reference_path", "view", "anchor_bbox", "panel_regions")):
            raise ValueError("A reference photograph, view, registration anchor and panel map are required.")
        before = _read(attachment["reference_path"])
        if current.shape != before.shape:
            raise ValueError("Reference and claim must use matched framing and orientation.")
        if np.array_equal(before, current):
            raise ValueError("Identical reference and claim pixels provide no independent observation.")
        registration = _align(before, current, attachment["anchor_bbox"])
    except (OSError, ValueError, Image.DecompressionBombError, cv2.error) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else f"Photograph could not be decoded ({type(exc).__name__})."
        return [_insufficient(reason)]
    observations = []
    for zone, panel in attachment["panel_regions"].items():
        try:
            if _overlap(panel, attachment["anchor_bbox"]):
                raise ValueError("The registration anchor overlaps the inspected panel.")
            observations.append(_compare_region(before, current, zone, panel, registration))
        except (ValueError, cv2.error) as exc:
            observations.append(_insufficient(str(exc), zone))
    return observations


def enrich_photos(claim, extraction):
    """Return an enriched copy. Retain one quality/outcome event per inspected panel."""
    events = [event for event in extraction["events"] if event["stage"] != "image"]
    evidence = list(extraction["evidences"])
    for index, attachment in enumerate(claim["attachments"], 1):
        if attachment["type"] != "image":
            continue
        if not Path(attachment["path"]).is_file():
            events.append({"stage": "image", "state": "low_quality",
                           "reason": f"{attachment['ref']}: declared photo is unavailable."})
            continue
        for number, observation in enumerate(_inspect(attachment), 1):
            observation.update(view=attachment.get("view"), reference_ref=attachment.get("reference_ref"),
                               geometry_ref=attachment["claim_ref"], method="registered_panel_difference")
            usable = observation["quality"] == "usable"
            source = attachment["ref"]
            if usable:
                source += "#bbox=" + ",".join(str(v) for v in observation["bbox"])
            detail = observation["reason"]
            if observation["zone"]:
                detail += f" Panel: {observation['zone']}."
            evidence.append({"evidence_id": f"ev-photo-{index}-{number}", "source_type": "image",
                             "source_ref": source, "claim": detail, "confidence": 0.9 if usable else 0.0,
                             "attributes": {"photo_observation": observation}})
            events.append({"stage": "image", "state": "processed" if usable else "low_quality",
                           "reason": f"{attachment['ref']}: {detail}"})
    return {**extraction, "events": events, "evidences": evidence}
