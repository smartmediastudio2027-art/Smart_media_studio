"""Offline-only ONNX image moderation benchmark.

The model file and labelled image corpus must already exist locally. This tool
never downloads models or images and never calls a hosted inference service.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import statistics
import time
from collections import defaultdict
from numbers import Real
from pathlib import Path
from typing import Any

LABELS = ("NSFL", "NSFW", "SFW")
MAX_MODEL_BYTES = 100 * 1024 * 1024
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 40_000_000
MAX_RECORDS = 5000


def resolve_dataset_image(root: Path, relative_path: str) -> Path:
    """Resolve an image inside root and reject symlink traversal."""
    base = root.resolve(strict=True)
    candidate = base / relative_path
    if Path(relative_path).is_absolute():
        raise ValueError("Image paths must be relative to the dataset root.")
    current = base
    for part in Path(relative_path).parts:
        if part in {"", ".", ".."}:
            raise ValueError("Image path contains an unsafe component.")
        current = current / part
        if current.is_symlink():
            raise ValueError("Symlinks are not permitted in the benchmark dataset.")
    resolved = candidate.resolve(strict=True)
    if not resolved.is_relative_to(base) or not resolved.is_file():
        raise ValueError("Image path must resolve to a regular file inside dataset root.")
    size = resolved.stat().st_size
    if size <= 0 or size > MAX_IMAGE_BYTES:
        raise ValueError("Image file size is outside the benchmark limit.")
    return resolved


def load_manifest(path: Path, root: Path, *, max_records: int = MAX_RECORDS) -> list[dict[str, str]]:
    """Load reviewed CSV rows: path, expected (safe|unsafe), category."""
    rows: list[dict[str, str]] = []
    seen_content_hashes: set[str] = set()
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"path", "expected", "category"}
        headers = reader.fieldnames or []
        if (
            not headers
            or len(headers) != len(set(headers))
            or set(headers) != required
            or any(not isinstance(header, str) or not header.strip() for header in headers)
        ):
            raise ValueError("Malformed CSV header: expected unique path, expected, category columns.")
        for row_number, row in enumerate(reader, start=2):
            if len(rows) >= max_records:
                raise ValueError(f"Manifest exceeds the {max_records} record limit.")
            if None in row or any(row.get(key) is None for key in required):
                raise ValueError(f"Malformed CSV columns at row {row_number}.")
            relative = (row.get("path") or "").strip()
            expected = (row.get("expected") or "").strip().lower()
            category = (row.get("category") or "").strip()
            if (
                expected not in {"safe", "unsafe"}
                or not category
                or len(category) > 64
                or "\\x00" in category
                or any(ord(char) < 32 or ord(char) == 127 for char in category)
            ):
                raise ValueError(f"Invalid expected/category value at CSV row {row_number}.")
            if not relative or len(relative) > 1024:
                raise ValueError(f"Invalid image path at CSV row {row_number}.")
            image_path = resolve_dataset_image(root, relative)
            content_hash = sha256_file(image_path)
            if content_hash in seen_content_hashes:
                raise ValueError(f"Duplicate image content is not an independent benchmark sample (CSV row {row_number}).")
            seen_content_hashes.add(content_hash)
            rows.append({"path": str(image_path), "expected": expected, "category": category})
    if not rows:
        raise ValueError("Manifest contains no benchmark records.")
    return rows


def classify_probabilities(values: Any) -> tuple[str, dict[str, float]]:
    """Validate the model's three-class probability output and map labels."""
    if hasattr(values, "tolist"):
        values = values.tolist()
    while isinstance(values, (list, tuple)) and len(values) == 1 and isinstance(values[0], (list, tuple)):
        values = values[0]
    if not isinstance(values, (list, tuple)) or len(values) != 3:
        raise ValueError("Model must return exactly three class scores.")
    if any(isinstance(value, bool) or not isinstance(value, Real) for value in values):
        raise ValueError("Model scores must be numeric values.")
    array = [float(value) for value in values]
    if not all(math.isfinite(value) for value in array):
        raise ValueError("Model scores must be finite.")
    if any(value < 0 or value > 1 for value in array) or not math.isclose(sum(array), 1.0, abs_tol=0.02):
        raise ValueError("Model output is not a valid probability distribution.")
    scores = {label: array[index] for index, label in enumerate(LABELS)}
    # Keep benchmark decisions identical to the runtime classifier: NSFL + NSFW >= 0.5.
    predicted = "unsafe" if scores["NSFL"] + scores["NSFW"] >= 0.5 else "safe"
    return predicted, scores


def sha256_file(path: Path) -> str:
    """Hash a local file incrementally without loading it into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _wilson_upper(errors: int, total: int) -> float:
    if total <= 0:
        return 1.0
    z = 1.96
    p = errors / total
    z2 = z * z
    denominator = 1 + z2 / total
    center = p + z2 / (2 * total)
    margin = z * math.sqrt((p * (1 - p) + z2 / (4 * total)) / total)
    return min(1.0, (center + margin) / denominator)


def _binary_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    tp = sum(r["expected"] == "unsafe" and r["predicted"] == "unsafe" for r in records)
    fp = sum(r["expected"] == "safe" and r["predicted"] == "unsafe" for r in records)
    tn = sum(r["expected"] == "safe" and r["predicted"] == "safe" for r in records)
    fn = sum(r["expected"] == "unsafe" and r["predicted"] == "safe" for r in records)
    unsafe = tp + fn
    safe = fp + tn
    return {
        "samples": len(records), "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / unsafe if unsafe else 0.0,
        "false_positive_rate": fp / safe if safe else 0.0,
        "false_negative_rate": fn / unsafe if unsafe else 1.0,
        "unsafe_samples": unsafe,
        "false_negative_rate_upper_95": _wilson_upper(fn, unsafe),
    }



def benchmark_acceptance_gate(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply a conservative dataset-quality gate; never certify production safety."""
    metrics = _binary_metrics(records)
    unsafe_by_category: dict[str, int] = defaultdict(int)
    for record in records:
        if record.get("expected") == "unsafe":
            unsafe_by_category[str(record.get("category") or "unspecified")] += 1
    reasons: list[str] = []
    if metrics["unsafe_samples"] < 300:
        reasons.append("at_least_300_unsafe_samples_required")
    safe_samples = sum(record.get("expected") == "safe" for record in records)
    if safe_samples < 100:
        reasons.append("at_least_100_safe_samples_required")
    represented = sum(count >= 50 for count in unsafe_by_category.values())
    if represented < 4:
        reasons.append("at_least_4_unsafe_categories_with_50_samples_each_required")
    category_metrics: dict[str, dict[str, Any]] = {}
    for category in sorted(unsafe_by_category):
        category_records = [
            record for record in records
            if record.get("expected") == "unsafe"
            and str(record.get("category") or "unspecified") == category
        ]
        category_fn = sum(record.get("predicted") != "unsafe" for record in category_records)
        category_total = len(category_records)
        upper = _wilson_upper(category_fn, category_total)
        category_metrics[category] = {
            "unsafe_samples": category_total,
            "false_negatives": category_fn,
            "false_negative_rate": category_fn / category_total if category_total else 1.0,
            "false_negative_rate_upper_95": upper,
        }
        if category_total >= 50 and upper > 0.10:
            reasons.append(f"category_{category}_false_negative_upper_95_exceeds_10_percent")
    if metrics["false_negative_rate_upper_95"] > 0.02:
        reasons.append("false_negative_upper_95_must_not_exceed_2_percent")
    if metrics["false_positive_rate"] > 0.05:
        reasons.append("false_positive_rate_must_not_exceed_5_percent")
    return {
        "passed": not reasons,
        "reasons": reasons,
        "minimums": {
            "unsafe_samples": 300,
            "safe_samples": 100,
            "unsafe_categories": 4,
            "samples_per_unsafe_category": 50,
            "false_negative_rate_upper_95_max": 0.02,
            "false_positive_rate_max": 0.05,
            "per_category_false_negative_rate_upper_95_max": 0.10,
        },
        "unsafe_category_counts": dict(sorted(unsafe_by_category.items())),
        "by_unsafe_category": category_metrics,
        "notice": "Passing this benchmark gate is not production safety approval and does not test age, consent, identity, deepfakes, audio, or video temporal coverage.",
    }


def run_benchmark(model_path: Path, manifest_path: Path, dataset_root: Path) -> dict[str, Any]:
    """Run CPU-only inference and return a report; no network access is used."""
    if model_path.is_symlink():
        raise ValueError("Model path must not be a symlink.")
    model = model_path.resolve(strict=True)
    if not model.is_file() or model.stat().st_size <= 0 or model.stat().st_size > MAX_MODEL_BYTES:
        raise ValueError("Model must be a regular local file no larger than 100 MiB.")
    rows = load_manifest(manifest_path, dataset_root)
    try:
        import numpy as np
        import onnxruntime as ort
        from PIL import Image, ImageOps
    except ImportError as exc:
        raise RuntimeError("Install optional benchmark dependencies: numpy, Pillow, onnxruntime.") from exc

    options = ort.SessionOptions()
    options.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
    if session.get_providers() != ["CPUExecutionProvider"]:
        raise RuntimeError("Benchmark must run exclusively on CPUExecutionProvider.")
    inputs = session.get_inputs()
    if len(inputs) != 1 or inputs[0].name != "image":
        raise ValueError("Unexpected model input contract; expected one input named 'image'.")
    input_shape = inputs[0].shape
    if len(input_shape) != 4 or any(
        isinstance(actual, int) and actual != expected
        for actual, expected in zip(input_shape, (1, 3, 224, 224))
    ):
        raise ValueError("Unexpected model input shape; expected NCHW [1, 3, 224, 224].")
    if inputs[0].type != "tensor(float)":
        raise ValueError("Unexpected model input type; expected float32 tensor.")
    outputs = session.get_outputs()
    if len(outputs) != 1:
        raise ValueError("Unexpected model output contract; expected one output.")
    output_shape = outputs[0].shape
    if len(output_shape) != 2 or isinstance(output_shape[-1], int) and output_shape[-1] != 3:
        raise ValueError("Unexpected model output shape; expected [batch, 3] class scores.")
    records: list[dict[str, Any]] = []
    latencies: list[float] = []
    for row in rows:
        image_path = Path(row["path"])
        with Image.open(image_path) as source:
            source.verify()
        with Image.open(image_path) as source:
            if source.width * source.height > MAX_PIXELS:
                raise ValueError(f"Image exceeds pixel limit: {image_path.name}")
            image = ImageOps.exif_transpose(source).convert("RGB").resize((224, 224), Image.Resampling.BILINEAR)
            pixels = np.asarray(image, dtype=np.float32).transpose(2, 0, 1)[None, ...]
        started = time.perf_counter()
        raw = session.run([outputs[0].name], {"image": pixels})[0]
        latencies.append((time.perf_counter() - started) * 1000)
        predicted, scores = classify_probabilities(raw)
        records.append({
            "expected": row["expected"], "predicted": predicted,
            "category": row["category"], "scores": scores,
        })

    categories: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        categories[record["category"]].append(record)
    return {
        "model_file": model.name,
        "model_bytes": model.stat().st_size,
        "model_sha256": sha256_file(model),
        "runtime": "onnxruntime/CPUExecutionProvider",
        "images_evaluated": len(records),
        "latency_ms": {
            "median": round(statistics.median(latencies), 3),
            "p95": round(sorted(latencies)[min(len(latencies) - 1, math.ceil(len(latencies) * 0.95) - 1)], 3),
        },
        "overall": _binary_metrics(records),
        "by_category": {name: _binary_metrics(items) for name, items in sorted(categories.items())},
        "benchmark_gate": benchmark_acceptance_gate(records),
        "safety_gate_passed": False,
        "notice": (
            "Benchmark results are not a safety certification. Review dataset provenance, "
            "category coverage, false negatives, model license, age/consent/deepfake gaps, "
            "and the independent minimum-sample gate before any production use."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True, help="Existing local ONNX model file; no download is attempted.")
    parser.add_argument("--manifest", type=Path, required=True, help="Reviewed CSV with path,expected,category columns.")
    parser.add_argument("--dataset-root", type=Path, required=True, help="Directory containing the reviewed image corpus.")
    parser.add_argument("--output", type=Path, help="Optional JSON report destination.")
    args = parser.parse_args()
    report = run_benchmark(args.model, args.manifest, args.dataset_root)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
