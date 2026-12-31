# Persian ASR (optional local deployment)

The API image builds a pinned `whisper.cpp` CLI binary. The transcription
endpoint is opt-in and disabled by default. It does not download model weights
or call a paid hosted inference service.

## Runtime configuration

The Docker Compose setup mounts the host `./models` directory read-only at
`/models`. Place a compatible Persian GGML model there, then set:

- `ASR_ENABLED=true`
- `ASR_BINARY_PATH=/usr/local/bin/whisper-cli`
- `ASR_MODEL_PATH=/models/ggml-base-persian-q8_0.bin`
- `ASR_TIMEOUT_SECONDS=600`
- `ASR_MAX_DURATION_SECONDS=600`

The API image includes `ffmpeg`, `ffprobe` and the pinned `whisper-cli`
binary. Keep model weights outside the source repository and outside
user-upload directories. The API checks that both executable and model file
exist before processing.

## First low-resource model candidate

`armantee/whisper-base-persian-ggml` is an 81.8 MB quantized Persian Whisper
Base checkpoint for whisper.cpp, licensed Apache-2.0. Its model card lists:

- File: `ggml-base-persian-q8_0.bin`
- SHA-256: `a8bcb0746be5c9741ba8d1c87c89cccb6fa1452e7878275071f5165a7c43f4a7`

The repository includes an explicit downloader that stores the file under
`./models` only after checking the exact byte count and SHA-256. From the
repository root, run:

```bash
python scripts/download_persian_asr_model.py
```

The command is opt-in: it is not part of Docker build or application startup.
It downloads about 82 MB from Hugging Face, uses no paid inference service,
does not overwrite an existing unverified file, and removes partial downloads
when verification fails. After downloading, enable ASR only in a deployment
that has enough CPU/RAM and has completed the consented Persian benchmark.

This is a low-resource smoke-test candidate, not a quality winner claim. See
the [model card](https://huggingface.co/armantee/whisper-base-persian-ggml).

## Higher-quality candidates for benchmarking

Compare `areffarhadi/Taraneh-WMedium` (MIT) and
`areffarhadi/Taraneh-WLarge` (MIT) for stronger Persian recognition and
word-level alignment. These checkpoints are documented for Transformers and
CTranslate2; they are not drop-in GGML files for the current whisper.cpp
adapter. They need a separate adapter and substantially more storage/compute.

A Persian large-v3-turbo GGML candidate is
`pejmans21/whisper-large-v3-turbo-persian-ggml` (CC-BY-4.0), but its model
card reports WER/CER on a limited set of mostly read speech. Treat published
numbers as model-card results, not a guarantee for our narration.

## Validation before production

Benchmark at least 30 consented Persian clips covering formal narration,
conversational speech, legal vocabulary, names, silence, music and varied
microphones. Keep human-corrected reference transcripts locally and compare each
hypothesis with `app.asr_benchmark.score_transcript(reference, hypothesis)`;
the helper reports normalized word error rate (WER), character error rate
(CER), and edit counts without sending text outside the deployment. Also measure
hallucination on silence, timing drift, CPU/RAM and real-time factor. Report
results by clip category as well as aggregate scores; human review remains
required for legal content and subtitles. Never use unconsented recordings.

## API

`POST /api/v1/quality/speech/assets/{asset_id}/transcribe`

Requires authentication and an audio asset owned by the caller. Returns a
transcript, segment timestamps and the existing Persian speech-quality
preflight report. ASR output is explicitly marked unverified.
