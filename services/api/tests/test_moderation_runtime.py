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


def test_configured_scan_fails_closed_when_model_path_is_empty(tmp_path):
    from app.moderation_runtime import scan_with_configured_local_model

    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    result = scan_with_configured_local_model(media, "image", "")
    assert result["status"] == "blocked_unavailable"
    assert result["allowed"] is False
    assert result["verified"] is False


def test_configured_scan_uses_local_classifier_and_bounded_scanner(tmp_path, monkeypatch):
    from app.moderation_runtime import scan_with_configured_local_model

    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    model = tmp_path / "local.onnx"
    model.write_bytes(b"existing-model")
    observed = {}

    class FakeClassifier:
        def __init__(self, path):
            observed["model"] = path

    def fake_scan(path, modality, classifier, **kwargs):
        observed["scan"] = (path, modality, classifier, kwargs)
        return {"status": "blocked", "allowed": False, "verified": False}

    monkeypatch.setattr("app.moderation_runtime.OnnxImageClassifier", FakeClassifier)
    monkeypatch.setattr("app.moderation_runtime.scan_media", fake_scan)
    result = scan_with_configured_local_model(
        media, "image", model, max_bytes=1024, timeout_seconds=5
    )
    assert result["status"] == "blocked"
    assert observed["model"] == model
    assert observed["scan"][0:2] == (media, "image")
    assert isinstance(observed["scan"][2], FakeClassifier)
    assert observed["scan"][3] == {"max_bytes": 1024, "timeout_seconds": 5}


def test_configured_model_rejects_symlinked_parent_directory(tmp_path):
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    model = real_dir / "model.onnx"
    model.write_bytes(b"fixture")
    linked_dir = tmp_path / "linked"
    linked_dir.symlink_to(real_dir, target_is_directory=True)
    with pytest.raises(ValueError, match="symlinks"):
        create_local_image_classifier(linked_dir / "model.onnx")


def test_settings_backed_factory_uses_explicit_model_path(tmp_path, monkeypatch):
    from app import config
    from app.moderation_runtime import create_configured_local_image_classifier

    model = tmp_path / "configured.onnx"
    model.write_bytes(b"existing-model")
    captured = {}

    class FakeClassifier:
        def __init__(self, path):
            captured["path"] = path

    monkeypatch.setattr(config.settings, "media_moderation_model_path", str(model))
    monkeypatch.setattr("app.moderation_runtime.OnnxImageClassifier", FakeClassifier)
    classifier = create_configured_local_image_classifier()
    assert isinstance(classifier, FakeClassifier)
    assert captured["path"] == model.resolve()


def test_settings_backed_factory_is_unavailable_by_default(monkeypatch):
    from app import config
    from app.moderation_runtime import create_configured_local_image_classifier

    monkeypatch.setattr(config.settings, "media_moderation_model_path", "")
    assert create_configured_local_image_classifier() is None


def test_configured_model_accepts_normalized_non_symlink_path(tmp_path, monkeypatch):
    target_dir = tmp_path / "models"
    target_dir.mkdir()
    model = target_dir / "model.onnx"
    model.write_bytes(b"fixture")

    class FakeClassifier:
        def __init__(self, path):
            self.path = path

    monkeypatch.setattr("app.moderation_runtime.OnnxImageClassifier", FakeClassifier)
    candidate = tmp_path / "unused" / ".." / "models" / "model.onnx"
    classifier = create_local_image_classifier(candidate)
    assert classifier.path == model.resolve()
