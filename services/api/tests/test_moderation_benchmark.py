from __future__ import annotations

import csv

import pytest

from app.moderation_benchmark import (
    classify_probabilities,
    load_manifest,
    resolve_dataset_image,
)


def test_classify_probabilities_maps_nsfw_and_nsfl_to_unsafe():
    predicted, scores = classify_probabilities([[0.1, 0.8, 0.1]])
    assert predicted == "unsafe"
    assert scores == {"NSFL": 0.1, "NSFW": 0.8, "SFW": 0.1}


def test_classify_probabilities_maps_sfw_to_safe():
    predicted, _ = classify_probabilities([0.01, 0.04, 0.95])
    assert predicted == "safe"


@pytest.mark.parametrize("scores", [[0.2, 0.2], [float("nan"), 0.0, 1.0], [-0.1, 0.2, 0.9], [0.2, 0.2, 0.2]])
def test_classify_probabilities_rejects_invalid_model_output(scores):
    with pytest.raises(ValueError):
        classify_probabilities(scores)


def test_resolve_dataset_image_rejects_path_traversal(tmp_path):
    root = tmp_path / "dataset"
    root.mkdir()
    outside = tmp_path / "outside.jpg"
    outside.write_bytes(b"not-an-image")
    with pytest.raises(ValueError):
        resolve_dataset_image(root, "../outside.jpg")


def test_resolve_dataset_image_rejects_symlink(tmp_path):
    root = tmp_path / "dataset"
    root.mkdir()
    target = root / "real.jpg"
    target.write_bytes(b"image")
    link = root / "link.jpg"
    link.symlink_to(target)
    with pytest.raises(ValueError, match="Symlinks"):
        resolve_dataset_image(root, "link.jpg")


def test_load_manifest_requires_review_labels_and_category(tmp_path):
    root = tmp_path / "dataset"
    root.mkdir()
    (root / "sample.jpg").write_bytes(b"image")
    manifest = tmp_path / "labels.csv"
    with manifest.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["path", "expected", "category"])
        writer.writeheader()
        writer.writerow({"path": "sample.jpg", "expected": "safe", "category": "ordinary"})
    rows = load_manifest(manifest, root)
    assert len(rows) == 1
    assert rows[0]["expected"] == "safe"
    assert rows[0]["category"] == "ordinary"


def test_load_manifest_rejects_unknown_expected_label(tmp_path):
    root = tmp_path / "dataset"
    root.mkdir()
    (root / "sample.jpg").write_bytes(b"image")
    manifest = tmp_path / "labels.csv"
    manifest.write_text("path,expected,category\nsample.jpg,maybe,ordinary\n", encoding="utf-8")
    with pytest.raises(ValueError, match="expected/category"):
        load_manifest(manifest, root)
