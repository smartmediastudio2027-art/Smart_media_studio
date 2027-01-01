from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from app.moderation_runtime import create_local_image_classifier


def test_empty_model_path_keeps_local_classifier_unavailable():
    assert create_local_image_classifier("") is None
    assert create_local_image_classifier(None) is None
    assert create_local_image_classifier("   ") is None


def test_configured_model_must_already_exist(tmp_path):
    with pytest.raises(ValueError, match="does not exist"):
        create_local_image_classifier(tmp_path / "missing.onnx")


def test_configured_model_rejects_symlink(tmp_path):
    target = tmp_path / "model.onnx"
    target.write_bytes(b"fixture")
    link = tmp_path / "linked-model.onnx"
    link.symlink_to(target)
    with pytest.raises(ValueError, match="symlink"):
        create_local_image_classifier(link)


def test_configured_model_uses_local_onnx_classifier(tmp_path, monkeypatch):
    model = tmp_path / "reviewed-model.onnx"
    model.write_bytes(b"existing-model")
    marker = object()

    class FakeClassifier:
        def __init__(self, path):
            assert path == model
            self.marker = marker

    monkeypatch.setattr("app.moderation_runtime.OnnxImageClassifier", FakeClassifier)
    classifier = create_local_image_classifier(str(model))
    assert classifier.marker is marker
