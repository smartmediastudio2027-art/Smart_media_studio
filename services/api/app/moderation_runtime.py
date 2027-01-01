"""Explicitly configured local media moderation model loader.

This module never downloads weights or enables the production safety gate.
An empty path means no classifier is available.
"""
from __future__ import annotations

import os
from pathlib import Path

from app.media_moderation import scan_media
from app.onnx_image_classifier import OnnxImageClassifier


def create_local_image_classifier(model_path: str | Path | None) -> OnnxImageClassifier | None:
    """Load only an already-present local ONNX file explicitly selected by config."""
    if model_path is None or not str(model_path).strip():
        return None
    path = Path(os.path.abspath(Path(model_path).expanduser()))
    # Inspect every existing path component so a symlinked parent cannot hide
    # behind an otherwise regular model filename.
    if any(component.is_symlink() for component in (path, *path.parents)):
        raise ValueError("Moderation model path must not traverse symlinks.")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise ValueError("Configured moderation model file does not exist.") from exc
    if not resolved.is_file():
        raise ValueError("Configured moderation model file does not exist.")
    return OnnxImageClassifier(resolved)


def scan_with_configured_local_model(
    media_path: str | Path,
    modality: str,
    model_path: str | Path | None,
    **scan_limits: object,
) -> dict:
    """Run the fail-closed scanner with the explicitly configured local model.

    This is an opt-in integration seam for controlled tests and future worker
    wiring. It does not approve MediaAsset records or change API readiness.
    """
    classifier = create_local_image_classifier(model_path)
    return scan_media(Path(media_path), modality, classifier, **scan_limits)


def create_configured_local_image_classifier() -> OnnxImageClassifier | None:
    """Load the model selected by application settings, without enabling approval."""
    from app.config import settings

    return create_local_image_classifier(settings.media_moderation_model_path)
