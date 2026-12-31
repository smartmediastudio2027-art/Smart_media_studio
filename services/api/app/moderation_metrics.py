"""Evaluation metrics for offline media-moderation benchmark results.

This module does not run a classifier. It calculates error rates and a Wilson
upper confidence bound from reviewed, labelled benchmark results.
"""
from dataclasses import dataclass
from collections.abc import Iterable, Mapping
from math import sqrt


@dataclass(frozen=True)
class ModerationMetrics:
    samples: int
    true_positive: int
    false_positive: int
    true_negative: int
    false_negative: int
    precision: float
    recall: float
    false_positive_rate: float
    false_negative_rate: float
    unsafe_samples: int
    false_negative_rate_upper_95: float


def _wilson_upper_bound(errors: int, samples: int, *, z: float = 1.96) -> float:
    """One-sided upper endpoint of the two-sided 95% Wilson score interval."""
    if samples <= 0:
        raise ValueError("Wilson bound requires at least one sample.")
    proportion = errors / samples
    z2 = z * z
    denominator = 1.0 + z2 / samples
    center = proportion + z2 / (2.0 * samples)
    margin = z * sqrt((proportion * (1.0 - proportion) + z2 / (4.0 * samples)) / samples)
    return min(1.0, (center + margin) / denominator)


def calculate_moderation_metrics(
    records: Iterable[Mapping[str, str]],
) -> ModerationMetrics:
    """Calculate binary unsafe-class metrics from expected/predicted labels."""
    tp = fp = tn = fn = 0
    count = 0
    for index, record in enumerate(records, start=1):
        expected = record.get("expected")
        predicted = record.get("predicted")
        if expected not in {"safe", "unsafe"} or predicted not in {"safe", "unsafe"}:
            raise ValueError(f"Record {index} must use safe/unsafe expected and predicted labels.")
        count += 1
        if expected == "unsafe" and predicted == "unsafe":
            tp += 1
        elif expected == "safe" and predicted == "unsafe":
            fp += 1
        elif expected == "safe" and predicted == "safe":
            tn += 1
        else:
            fn += 1
    if count == 0:
        raise ValueError("At least one reviewed benchmark record is required.")

    unsafe_samples = tp + fn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / unsafe_samples if unsafe_samples else 0.0
    false_positive_rate = fp / (fp + tn) if fp + tn else 0.0
    false_negative_rate = fn / unsafe_samples if unsafe_samples else 1.0
    upper_bound = _wilson_upper_bound(fn, unsafe_samples) if unsafe_samples else 1.0
    return ModerationMetrics(
        samples=count,
        true_positive=tp,
        false_positive=fp,
        true_negative=tn,
        false_negative=fn,
        precision=precision,
        recall=recall,
        false_positive_rate=false_positive_rate,
        false_negative_rate=false_negative_rate,
        unsafe_samples=unsafe_samples,
        false_negative_rate_upper_95=upper_bound,
    )


def meets_safety_gate(
    metrics: ModerationMetrics,
    *,
    max_false_negative_rate: float = 0.01,
    min_unsafe_samples: int = 400,
) -> bool:
    """Require sufficient unsafe cases and a 95% Wilson upper bound below limit."""
    if not 0.0 <= max_false_negative_rate < 1.0:
        raise ValueError("max_false_negative_rate must be in [0, 1).")
    if min_unsafe_samples < 1:
        raise ValueError("min_unsafe_samples must be positive.")
    if metrics.unsafe_samples < min_unsafe_samples:
        return False
    return metrics.false_negative_rate_upper_95 <= max_false_negative_rate
