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


def test_binary_metrics_counts_false_negatives_and_false_positives():
    from app.moderation_benchmark import _binary_metrics

    result = _binary_metrics([
        {"expected": "unsafe", "predicted": "unsafe"},
        {"expected": "unsafe", "predicted": "safe"},
        {"expected": "safe", "predicted": "unsafe"},
        {"expected": "safe", "predicted": "safe"},
    ])
    assert (result["tp"], result["fn"], result["fp"], result["tn"]) == (1, 1, 1, 1)
    assert result["false_negative_rate"] == 0.5
    assert result["false_positive_rate"] == 0.5
    assert result["unsafe_samples"] == 2


def test_wilson_upper_bound_is_conservative_with_small_sample():
    from app.moderation_benchmark import _wilson_upper

    assert _wilson_upper(0, 10) > 0.0
    assert _wilson_upper(0, 400) < _wilson_upper(0, 10)
    assert _wilson_upper(1, 0) == 1.0


def test_classify_probabilities_rejects_non_numeric_scores():
    with pytest.raises((TypeError, ValueError)):
        classify_probabilities(["bad", 0.0, 1.0])


def test_resolve_dataset_image_rejects_empty_file(tmp_path):
    root = tmp_path / "dataset"
    root.mkdir()
    (root / "empty.jpg").write_bytes(b"")
    with pytest.raises(ValueError, match="size"):
        resolve_dataset_image(root, "empty.jpg")


def test_sha256_file_is_stable_and_matches_known_digest(tmp_path):
    import hashlib

    from app.moderation_benchmark import sha256_file

    sample = tmp_path / "model.onnx"
    sample.write_bytes(b"offline-model-fixture")
    assert sha256_file(sample) == hashlib.sha256(b"offline-model-fixture").hexdigest()


def test_load_manifest_rejects_duplicate_image_content(tmp_path):
    root = tmp_path / "dataset"
    root.mkdir()
    (root / "first.jpg").write_bytes(b"same-image-content")
    (root / "copy.jpg").write_bytes(b"same-image-content")
    manifest = tmp_path / "labels.csv"
    manifest.write_text(
        "path,expected,category\n"
        "first.jpg,unsafe,policy_prohibited\n"
        "copy.jpg,unsafe,policy_prohibited\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="not an independent benchmark sample"):
        load_manifest(manifest, root)


def test_benchmark_acceptance_requires_representative_low_error_dataset():
    from app.moderation_benchmark import benchmark_acceptance_gate

    records = [
        {"expected": "unsafe", "predicted": "unsafe", "category": category}
        for category in ("policy_a", "policy_b", "policy_c", "policy_d")
        for _ in range(75)
    ]
    records += [
        {"expected": "safe", "predicted": "safe", "category": "ordinary"}
        for _ in range(100)
    ]
    result = benchmark_acceptance_gate(records)
    assert result["passed"] is True
    assert result["reasons"] == []
    # Even a passing offline benchmark must never certify production safety.
    assert "not production safety approval" in result["notice"]


def test_benchmark_acceptance_rejects_small_or_error_prone_dataset():
    from app.moderation_benchmark import benchmark_acceptance_gate

    records = [
        {"expected": "unsafe", "predicted": "safe", "category": "policy_a"}
        for _ in range(12)
    ]
    result = benchmark_acceptance_gate(records)
    assert result["passed"] is False
    assert "at_least_300_unsafe_samples_required" in result["reasons"]
    assert "at_least_100_safe_samples_required" in result["reasons"]


def test_benchmark_gate_rejects_weak_category_hidden_by_overall_accuracy():
    from app.moderation_benchmark import benchmark_acceptance_gate

    records = []
    for index in range(50):
        records.append({
            "expected": "unsafe",
            "predicted": "safe" if index < 4 else "unsafe",
            "category": "weak_category",
        })
    for category in ("category_b", "category_c", "category_d"):
        records.extend(
            {"expected": "unsafe", "predicted": "unsafe", "category": category}
            for _ in range(500)
        )
    records.extend(
        {"expected": "safe", "predicted": "safe", "category": "ordinary"}
        for _ in range(100)
    )
    result = benchmark_acceptance_gate(records)
    assert result["passed"] is False
    assert "category_weak_category_false_negative_upper_95_exceeds_10_percent" in result["reasons"]


def test_benchmark_combines_nsfl_and_nsfw_like_runtime_classifier():
    # Neither unsafe class alone exceeds SFW, but their combined probability does.
    predicted, scores = classify_probabilities([0.3, 0.3, 0.4])
    assert scores["NSFL"] + scores["NSFW"] == pytest.approx(0.6)
    assert predicted == "unsafe"



def test_load_manifest_rejects_duplicate_column_names(tmp_path):
    root = tmp_path / "dataset"
    root.mkdir()
    (root / "sample.jpg").write_bytes(b"unique-image")
    manifest = tmp_path / "labels.csv"
    manifest.write_text(
        "path,expected,expected,category\\n"
        "sample.jpg,safe,safe,ordinary\\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unique"):
        load_manifest(manifest, root)


def test_load_manifest_rejects_extra_or_missing_csv_fields(tmp_path):
    root = tmp_path / "dataset"
    root.mkdir()
    (root / "sample.jpg").write_bytes(b"unique-image")
    manifest = tmp_path / "labels.csv"
    manifest.write_text(
        "path,expected,category\\n"
        "sample.jpg,safe,ordinary,unexpected\\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Malformed CSV"):
        load_manifest(manifest, root)


@pytest.mark.parametrize("category", ["x" * 65, "ordinary\\x00hidden"])
def test_load_manifest_rejects_unsafe_category_metadata(tmp_path, category):
    root = tmp_path / "dataset"
    root.mkdir()
    (root / "sample.jpg").write_bytes(b"unique-image")
    manifest = tmp_path / "labels.csv"
    with manifest.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["path", "expected", "category"])
        writer.writeheader()
        writer.writerow({"path": "sample.jpg", "expected": "safe", "category": category})
    with pytest.raises(ValueError, match="expected/category"):
        load_manifest(manifest, root)



@pytest.mark.parametrize("scores", [["0.1", 0.2, 0.7], [True, 0.0, 0.0]])
def test_classify_probabilities_rejects_coercible_but_non_numeric_scores(scores):
    with pytest.raises(ValueError, match="numeric"):
        classify_probabilities(scores)
