#!/usr/bin/env python3
"""Explicitly download the optional Persian ASR model after checksum verification."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))

from app.model_download import MODEL_FILENAME, download_model  # noqa: E402


def main() -> int:
    destination = ROOT / "models" / MODEL_FILENAME
    try:
        result = download_model(destination)
    except (OSError, ValueError) as exc:
        print(f"Model download failed: {exc}", file=sys.stderr)
        return 1
    print(f"Verified Persian ASR model: {result}")
    print("To enable local ASR, set ASR_ENABLED=true in the deployment environment.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
