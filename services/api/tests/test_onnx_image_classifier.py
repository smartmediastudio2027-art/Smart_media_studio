from __future__ import annotations

import hashlib
import sys
from types import SimpleNamespace

import pytest

from app.onnx_image_classifier import OnnxImageClassifier, unsafe_probability


def test_unsafe_probability_sums_nsfl_and_nsfw():
    assert unsafe_probability([[0.1, 0.7, 0.2]]) == pytest.approx(0.8)


@pytest.mark.parametrize("values", [[0.1, 0.2], [0.1, 0.2, 0.3], [float("nan"), 0, 1], [-0.1, 0.5, 0.6]])
def test_unsafe_probability_rejects_invalid_scores(values):
    with pytest.raises(ValueError):
        unsafe_probability(values)


def test_classifier_rejects_missing_model_before_optional_import(tmp_path):
    with pytest.raises(FileNotFoundError):
        OnnxImageClassifier(tmp_path / "missing.onnx")


def test_classifier_rejects_symlink_model(tmp_path):
    target = tmp_path / "model.onnx"
    target.write_bytes(b"onnx")
    link = tmp_path / "model-link.onnx"
    link.symlink_to(target)
    with pytest.raises(ValueError, match="symlink"):
        OnnxImageClassifier(link)


def test_classifier_runs_local_cpu_session_and_returns_unsafe_score(tmp_path, monkeypatch):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"onnx")

    class FakeSession:
        def __init__(self, *args, **kwargs):
            self.providers = kwargs["providers"]

        def get_providers(self):
            return self.providers

        def get_inputs(self):
            return [SimpleNamespace(name="image", type="tensor(float)", shape=[1, 3, 224, 224])]

        def get_outputs(self):
            return [SimpleNamespace(name="scores", shape=[1, 3])]

        def run(self, names, inputs):
            assert names == ["scores"]
            assert "image" in inputs
            return [[[0.1, 0.8, 0.1]]]

    fake_ort = SimpleNamespace(
        SessionOptions=lambda: SimpleNamespace(intra_op_num_threads=0, inter_op_num_threads=0),
        InferenceSession=FakeSession,
    )
    monkeypatch.setitem(sys.modules, "onnxruntime", fake_ort)
    classifier = OnnxImageClassifier(model)
    assert classifier.model_sha256 == hashlib.sha256(b"onnx").hexdigest()

    class FakeImage:
        width = 320
        height = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def verify(self):
            return None

        def convert(self, mode):
            return self

        def resize(self, size, resample=None):
            assert size == (224, 224)
            return self

    class FakeImageFactory:
        @staticmethod
        def open(path):
            return FakeImage()

    class FakePixels:
        def transpose(self, *args):
            return self

        def __getitem__(self, key):
            return self

    fake_numpy = SimpleNamespace(float32="float32", asarray=lambda *args, **kwargs: FakePixels())
    fake_pil = SimpleNamespace(Image=SimpleNamespace(open=FakeImageFactory.open, Resampling=SimpleNamespace(BILINEAR=1)),
                               ImageOps=SimpleNamespace(exif_transpose=lambda image: image))
    monkeypatch.setitem(sys.modules, "numpy", fake_numpy)
    monkeypatch.setitem(sys.modules, "PIL", fake_pil)

    image = tmp_path / "frame.jpg"
    image.write_bytes(b"image")
    assert abs(classifier.predict_unsafe_score(image) - 0.9) < 1e-9


def test_classifier_rejects_unexpected_model_input_contract(tmp_path, monkeypatch):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"onnx")

    class BadSession:
        def __init__(self, *args, **kwargs):
            pass

        def get_providers(self):
            return ["CPUExecutionProvider"]

        def get_inputs(self):
            return [SimpleNamespace(name="wrong", type="tensor(float)", shape=[1, 3, 224, 224])]

        def get_outputs(self):
            return [SimpleNamespace(name="scores", shape=[1, 3])]

    monkeypatch.setitem(sys.modules, "onnxruntime", SimpleNamespace(
        SessionOptions=lambda: SimpleNamespace(),
        InferenceSession=BadSession,
    ))
    with pytest.raises(ValueError, match="input"):
        OnnxImageClassifier(model)



@pytest.mark.parametrize("values", [["0.1", 0.2, 0.7], [True, 0.0, 0.0]])
def test_unsafe_probability_rejects_coercible_but_non_numeric_values(values):
    with pytest.raises(ValueError, match="numeric"):
        unsafe_probability(values)


def test_classifier_rejects_output_batch_dimension_other_than_one(tmp_path, monkeypatch):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"onnx")

    class BadBatchSession:
        def __init__(self, *args, **kwargs):
            pass

        def get_providers(self):
            return ["CPUExecutionProvider"]

        def get_inputs(self):
            return [SimpleNamespace(name="image", type="tensor(float)", shape=[1, 3, 224, 224])]

        def get_outputs(self):
            return [SimpleNamespace(name="scores", shape=[2, 3])]

    monkeypatch.setitem(sys.modules, "onnxruntime", SimpleNamespace(
        SessionOptions=lambda: SimpleNamespace(),
        InferenceSession=BadBatchSession,
    ))
    with pytest.raises(ValueError, match="batch dimension"):
        OnnxImageClassifier(model)
