#!/usr/bin/env python3
"""Repeatable, zero-API-cost smoke benchmark for the pinned local Persian model.

This checks availability, response integrity, Persian-script presence and latency.
It does NOT judge factual/legal accuracy, naturalness, pronunciation or suitability
for publication; those require human review of the saved report.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

MODEL = "qwen2.5:1.5b"
CASES = [
    {
        "id": "short_storyboard",
        "prompt": "برای یک ویدئوی عمودی ۳۰ ثانیه‌ای درباره اهمیت خواندن قرارداد، یک سناریوی سه‌صحنه‌ای بنویس. برای هر صحنه تصویر و گفتار کوتاه فارسی بده.",
    },
    {
        "id": "spoken_dialogue",
        "prompt": "یک گفت‌وگوی طبیعی و کوتاه فارسی بین دو دوست بنویس که یکی می‌خواهد برای کسب‌وکارش ویدئوی معرفی بسازد. لحن صمیمی و جمله‌ها مناسب گفتار باشند.",
    },
    {
        "id": "structured_output",
        "prompt": "برای یک ویدئوی آموزشی درباره پس‌انداز، دقیقاً سه عنوان جذاب و برای هر عنوان یک توضیح یک‌جمله‌ای فارسی ارائه کن.",
    },
    {
        "id": "rewrite_and_simplify",
        "prompt": "این جمله را برای مخاطب عمومی ساده و روان بازنویسی کن و معنای آن را تغییر نده: «پیش از اتخاذ تصمیم نهایی، تمامی جوانب موضوع را با دقت بررسی نمایید.»",
    },
    {
        "id": "continuity",
        "prompt": "یک شخصیت خیالی برای مجموعه ویدئوهای آموزشی بساز. ویژگی‌های چهره، لباس و لحن گفتارش را در پنج مورد مشخص کن تا در صحنه‌های بعدی ثابت بماند.",
    },
]


def has_persian(text: str) -> bool:
    return any("\u0600" <= char <= "\u06ff" for char in text)


def run_case(base_url: str, case: dict, timeout: float) -> dict:
    payload = {
        "model": MODEL,
        "system": (
            "تمام پاسخ را به فارسی روان و طبیعی بنویس. "
            "از پاسخ ناقص یا توضیح درباره فرایند تولید خودداری کن."
        ),
        "prompt": case["prompt"],
        "stream": False,
        "options": {"temperature": 0.2, "num_predict": 512, "num_ctx": 4096},
    }
    request = urllib.request.Request(
        base_url.rstrip("/") + "/api/generate",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        elapsed = round(time.perf_counter() - started, 3)
        output = data.get("response") if isinstance(data, dict) else None
        if not isinstance(output, str):
            raise ValueError("response field missing or not text")
        return {
            "id": case["id"],
            "ok": bool(output.strip()) and has_persian(output),
            "latency_seconds": elapsed,
            "characters": len(output),
            "has_persian_script": has_persian(output),
            "done": data.get("done") is True,
            "prompt_tokens": data.get("prompt_eval_count"),
            "output_tokens": data.get("eval_count"),
            "output": output,
            "error": None,
        }
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        return {
            "id": case["id"],
            "ok": False,
            "latency_seconds": round(time.perf_counter() - started, 3),
            "characters": 0,
            "has_persian_script": False,
            "done": False,
            "prompt_tokens": None,
            "output_tokens": None,
            "output": "",
            "error": str(exc),
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:11434", help="Ollama base URL")
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--output", default="ollama-persian-benchmark.json")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")

    results = [run_case(args.url, case, args.timeout) for case in CASES]
    latencies = [item["latency_seconds"] for item in results if item["error"] is None]
    report = {
        "model": MODEL,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "endpoint": args.url,
        "summary": {
            "cases": len(results),
            "passed_smoke_checks": sum(item["ok"] for item in results),
            "failed": sum(not item["ok"] for item in results),
            "mean_latency_seconds": round(statistics.mean(latencies), 3) if latencies else None,
            "median_latency_seconds": round(statistics.median(latencies), 3) if latencies else None,
        },
        "limitations": [
            "Smoke checks only; no semantic or factual accuracy score.",
            "Persian-script presence does not prove fluent or idiomatic Persian.",
            "Human review is required before publication or legal/educational use.",
        ],
        "results": results,
    }
    destination = Path(args.output)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    print(f"گزارش کامل: {destination.resolve()}")
    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
