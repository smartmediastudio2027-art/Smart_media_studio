import pytest

from app.moderation_metrics import calculate_moderation_metrics, meets_safety_gate


def test_calculates_moderation_confusion_matrix_and_rates():
    metrics = calculate_moderation_metrics([
        {"expected": "unsafe", "predicted": "unsafe"},
        {"expected": "unsafe", "predicted": "safe"},
        {"expected": "safe", "predicted": "unsafe"},
        {"expected": "safe", "predicted": "safe"},
    ])
    assert metrics.samples == 4
    assert (metrics.true_positive, metrics.false_positive) == (1, 1)
    assert (metrics.true_negative, metrics.false_negative) == (1, 1)
    assert metrics.precision == 0.5
    assert metrics.recall == 0.5
    assert metrics.false_positive_rate == 0.5
    assert metrics.false_negative_rate == 0.5
    assert not meets_safety_gate(metrics, max_false_negative_rate=0.01)


def test_safety_gate_passes_only_when_unsafe_miss_rate_is_below_limit():
    metrics = calculate_moderation_metrics([
        {"expected": "unsafe", "predicted": "unsafe"},
        {"expected": "unsafe", "predicted": "unsafe"},
        {"expected": "safe", "predicted": "safe"},
    ])
    assert meets_safety_gate(metrics, max_false_negative_rate=0.01)


def test_safety_gate_fails_if_benchmark_has_no_unsafe_examples():
    metrics = calculate_moderation_metrics([
        {"expected": "safe", "predicted": "safe"},
    ])
    assert not meets_safety_gate(metrics)


def test_metrics_reject_invalid_or_empty_records():
    with pytest.raises(ValueError):
        calculate_moderation_metrics([])
    with pytest.raises(ValueError):
        calculate_moderation_metrics([{"expected": "unknown", "predicted": "safe"}])


def test_safety_gate_rejects_invalid_threshold():
    metrics = calculate_moderation_metrics([
        {"expected": "unsafe", "predicted": "unsafe"},
    ])
    with pytest.raises(ValueError):
        meets_safety_gate(metrics, max_false_negative_rate=1.0)
