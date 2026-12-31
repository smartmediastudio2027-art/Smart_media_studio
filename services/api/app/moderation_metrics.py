"""Evaluation metrics for offline media-moderation benchmark results.

This module does not run a classifier. It calculates error rates from a
reviewed, labelled benchmark manifest so model selection is evidence-based.
"""
from dataclasses import dataclass
from collections.abc import Iterable, Mapping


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

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    false_positive_rate = fp / (fp + tn) if fp + tn else 0.0
    false_negative_rate = fn / (fn + tp) if fn + tp else 0.0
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
    )


def meets_safety_gate(metrics: ModerationMetrics, *, max_false_negative_rate: float = 0.01) -> bool:
    """Require a bounded unsafe miss rate; empty unsafe class never passes."""
    if not 0.0 <= max_false_negative_rate < 1.0:
        raise ValueError("max_false_negative_rate must be in [0, 1).")
    if metrics.true_positive + metrics.false_negative == 0:
        return False
    return metrics.false_negative_rate <= max_false_negative_rate
