import json
from pathlib import Path
from shutil import copyfile

import pytest
from PIL import Image

from vericlaim.extract import extract
from vericlaim.intake import load_claim
from vericlaim.photo import enrich_photos


DATA = Path(__file__).resolve().parents[1] / "data"
PHOTOS = DATA / "photo-demo"


def _claim(tmp_path, name, **overrides):
    source = json.loads((DATA / "sample-claim" / "claim.json").read_text(encoding="utf-8"))
    geometry = json.loads((PHOTOS / "geometry.json").read_text(encoding="utf-8"))
    for frame in PHOTOS.glob("frame-*.jpg"):
        copyfile(frame, tmp_path / frame.name)
    source["attachments"] = [{**geometry, "path": name, **overrides}]
    manifest = tmp_path / "claim.json"
    manifest.write_text(json.dumps(source), encoding="utf-8")
    return load_claim(manifest)


def _observation(claim):
    baseline = extract(claim)
    result = enrich_photos(claim, baseline)
    assert len(result["evidences"]) == len(baseline["evidences"]) + 1
    assert [event["state"] for event in result["events"] if event["stage"] == "image"] != ["skipped"]
    photo, = [ev for ev in result["evidences"] if ev["source_type"] == "image"]
    return photo, photo["attributes"]["photo_observation"]


@pytest.mark.parametrize(("name", "status"), [
    ("frame-02.jpg", "no_visible_change"), ("frame-03.jpg", "damage_detected"),
])
def test_same_panel_separate_camera_frames(tmp_path, name, status):
    claim = _claim(tmp_path, name)
    # Use the same filename in both runs. Only input pixels differ.
    copyfile(tmp_path / name, tmp_path / "submitted.jpg")
    claim["attachments"][0].update(path=str(tmp_path / "submitted.jpg"), ref="submitted.jpg")
    photo, result = _observation(claim)
    assert result["status"] == status
    assert result["zone"] == "front-left" and result["quality"] == "usable"
    assert all(0 <= v <= 1 for v in result["bbox"])
    assert photo["source_ref"].startswith("submitted.jpg#bbox=")
    assert result["reference_ref"] == "frame-01.jpg"
    assert result["geometry_ref"] == "claim.json#/attachments/0"


def test_missing_file_records_quality_event_without_image_observation(tmp_path):
    claim = _claim(tmp_path, "unavailable.jpg")
    result = enrich_photos(claim, extract(claim))
    assert any(event["stage"] == "image" and event["state"] == "low_quality" for event in result["events"])
    assert all(ev["source_type"] != "image" for ev in result["evidences"])


@pytest.mark.parametrize("kind", ["duplicate", "blur", "no-map", "wrong-view", "overlap"])
def test_insufficient_photos_do_not_emit_damage(tmp_path, kind):
    claim = _claim(tmp_path, "frame-01.jpg" if kind == "duplicate" else "frame-03.jpg")
    item = claim["attachments"][0]
    if kind == "blur":
        Image.new("RGB", (330, 154), "grey").save(item["path"])
    if kind == "wrong-view":
        with Image.open(item["path"]) as image:
            image.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(tmp_path / "other.jpg")
        item["path"] = str(tmp_path / "other.jpg")
    if kind == "no-map":
        item.pop("panel_regions")
    if kind == "overlap":
        item["anchor_bbox"] = item["panel_regions"]["front-left"]
    photo, result = _observation(claim)
    assert result["status"] == "insufficient" and result["bbox"] is None
    assert photo["confidence"] == 0


@pytest.mark.parametrize("settings", [
    {"reference_path": "../private.jpg"}, {"anchor_bbox": [0.5, 0.1, 0.1, 0.8]},
    {"panel_regions": {"front": [0, 0, 2, 3]}},
])
def test_validate_reference_geometry(tmp_path, settings):
    with pytest.raises(ValueError):
        _claim(tmp_path, "frame-03.jpg", **settings)
