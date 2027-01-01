"""Explicitly configured local media moderation model loader.

This module never downloads weights or enables the production safety gate.
An empty path means no classifier is available.
"""
from __future__ import annotations

from pathlib import Path

from app.onnx_image_classifier import OnnxImageClassifier


def create_local_image_classifier(model_path: str | Path | None) -> OnnxImageClassifier | None:
    """Load only an already-present local ONNX file explicitly selected by config."""
    if model_path is None or not str(model_path).strip():
        return None
    path = Path(model_path).expanduser()
    if path.is_symlink():
        raise ValueError("Moderation model path must not be a symlink.")
    if not path.is_file():
        raise ValueError("Configured moderation model file does not exist.")
    return OnnxImageClassifier(path)
