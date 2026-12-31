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
    assert metrics.unsafe_samples == 2
    assert not meets_safety_gate(metrics, max_false_negative_rate=0.01)


def test_safety_gate_requires_400_unsafe_examples_even_with_zero_misses():
    metrics = calculate_moderation_metrics([
        {"expected": "unsafe", "predicted": "unsafe"} for _ in range(399)
    ])
    assert not meets_safety_gate(metrics)


def test_safety_gate_uses_wilson_upper_bound_not_only_observed_rate():
    metrics = calculate_moderation_metrics([
        {"expected": "unsafe", "predicted": "unsafe"} for _ in range(400)
    ])
    assert metrics.false_negative_rate == 0.0
    assert metrics.false_negative_rate_upper_95 < 0.01
    assert meets_safety_gate(metrics)


def test_safety_gate_fails_if_unsafe_miss_rate_is_too_high():
    metrics = calculate_moderation_metrics(
        [{"expected": "unsafe", "predicted": "unsafe"} for _ in range(400)]
        + [{"expected": "unsafe", "predicted": "safe"} for _ in range(8)]
    )
    assert not meets_safety_gate(metrics)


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


def test_safety_gate_rejects_invalid_threshold_or_sample_count():
    metrics = calculate_moderation_metrics([
        {"expected": "unsafe", "predicted": "unsafe"} for _ in range(400)
    ])
    with pytest.raises(ValueError):
        meets_safety_gate(metrics, max_false_negative_rate=1.0)
    with pytest.raises(ValueError):
        meets_safety_gate(metrics, min_unsafe_samples=0)
