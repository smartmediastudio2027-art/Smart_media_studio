"""Optional local ONNX image classifier adapter.

No model download, hosted inference, or production activation is performed.
The caller must supply an existing reviewed ONNX file.
"""
from __future__ import annotations

import hashlib
import math
import os
from numbers import Real
from pathlib import Path
from typing import Any

MAX_MODEL_BYTES = 100 * 1024 * 1024
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 16_777_216


def unsafe_probability(values: Any) -> float:
    """Return NSFL + NSFW probability from a validated 3-class output."""
    if hasattr(values, "tolist"):
        values = values.tolist()
    while isinstance(values, (list, tuple)) and len(values) == 1 and isinstance(values[0], (list, tuple)):
        values = values[0]
    if not isinstance(values, (list, tuple)) or len(values) != 3:
        raise ValueError("Expected exactly three class probabilities.")
    if any(isinstance(value, bool) or not isinstance(value, Real) for value in values):
        raise ValueError("Class probabilities must be numeric values.")
    scores = [float(value) for value in values]
    if not all(math.isfinite(value) and 0.0 <= value <= 1.0 for value in scores):
        raise ValueError("Class probabilities must be finite values in [0, 1].")
    if not math.isclose(sum(scores), 1.0, abs_tol=0.02):
        raise ValueError("Class scores must form a probability distribution.")
    return min(1.0, scores[0] + scores[1])


class OnnxImageClassifier:
    """CPU-only adapter for the OwenElliott 3-class ONNX model contract."""

    def __init__(self, model_path: Path):
        if model_path.is_symlink():
            raise ValueError("Model path must not be a symlink.")
        self.model_path = model_path.resolve(strict=True)
        if (
            not self.model_path.is_file()
            or self.model_path.stat().st_size <= 0
            or self.model_path.stat().st_size > MAX_MODEL_BYTES
        ):
            raise ValueError("Model must be a regular local file no larger than 100 MiB.")

        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise RuntimeError("Install optional onnxruntime to use the local classifier.") from exc

        options = ort.SessionOptions()
        options.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
        options.inter_op_num_threads = 1
        digest = hashlib.sha256()
        with self.model_path.open("rb") as model_stream:
            for chunk in iter(lambda: model_stream.read(1024 * 1024), b""):
                digest.update(chunk)
        self.model_sha256 = digest.hexdigest()
        self.session = ort.InferenceSession(
            str(self.model_path),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        if self.session.get_providers() != ["CPUExecutionProvider"]:
            raise RuntimeError("Classifier must run exclusively on CPUExecutionProvider.")
        inputs = self.session.get_inputs()
        outputs = self.session.get_outputs()
        if len(inputs) != 1 or inputs[0].name != "image":
            raise ValueError("Unexpected ONNX input; expected one input named 'image'.")
        if inputs[0].type != "tensor(float)" or len(inputs[0].shape) != 4:
            raise ValueError("Unexpected ONNX input type or shape.")
        if any(
            isinstance(actual, int) and actual != expected
            for actual, expected in zip(inputs[0].shape, (1, 3, 224, 224))
        ):
            raise ValueError("Expected ONNX input shape [1, 3, 224, 224].")
        if len(outputs) != 1 or len(outputs[0].shape) != 2:
            raise ValueError("Expected one ONNX output shaped [batch, 3].")
        output_batch, output_classes = outputs[0].shape
        if isinstance(output_batch, int) and output_batch != 1:
            raise ValueError("Expected ONNX output batch dimension 1.")
        if isinstance(output_classes, int) and output_classes != 3:
            raise ValueError("Expected three ONNX output classes.")
        self.output_name = outputs[0].name

    def predict_unsafe_score(self, image_path: Path) -> float:
        if image_path.is_symlink():
            raise ValueError("Image path must not be a symlink.")
        image_path = image_path.resolve(strict=True)
        if (
            not image_path.is_file()
            or image_path.stat().st_size <= 0
            or image_path.stat().st_size > MAX_IMAGE_BYTES
        ):
            raise ValueError("Image must be a regular local file no larger than 20 MiB.")
        try:
            import numpy as np
            from PIL import Image, ImageOps
        except ImportError as exc:
            raise RuntimeError("Install optional numpy and Pillow to classify local images.") from exc

        with Image.open(image_path) as source:
            source.verify()
        with Image.open(image_path) as source:
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise ValueError("Image exceeds the maximum pixel count.")
            image = (
                ImageOps.exif_transpose(source)
                .convert("RGB")
                .resize((224, 224), Image.Resampling.BILINEAR)
            )
            pixels = np.asarray(image, dtype=np.float32).transpose(2, 0, 1)[None, ...]
        output = self.session.run([self.output_name], {"image": pixels})[0]
        return unsafe_probability(output)
