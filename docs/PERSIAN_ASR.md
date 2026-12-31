# Persian ASR (optional local deployment)

The API includes an opt-in transcription endpoint backed by `whisper.cpp`.
It is disabled by default and does not download model weights or call a paid
hosted inference service.

## Runtime configuration

Set these environment variables only after installing the `whisper-cli`
binary and placing a compatible Persian GGML model on the server:

- `ASR_ENABLED=true`
- `ASR_BINARY_PATH=/usr/local/bin/whisper-cli`
- `ASR_MODEL_PATH=/models/persian-model.ggml`
- `ASR_TIMEOUT_SECONDS=600`
- `ASR_MAX_DURATION_SECONDS=600`

The server also requires `ffmpeg` and `ffprobe` (already installed in the
API image). Keep the model file outside the source repository and outside
user-upload directories. Do not enable this endpoint until the model's
license, checksum, memory needs and Persian test quality have been checked.

## Model evaluation notes

A lightweight initial candidate compatible with whisper.cpp is
\`armantee/whisper-base-persian-ggml\` (Apache-2.0), a quantized 81.8 MB
Persian Whisper Base checkpoint. Its model card supplies a SHA-256 checksum;
verify it after downloading. This is a practical smoke-test candidate, not a
quality winner claim. See the [model card](https://huggingface.co/armantee/whisper-base-persian-ggml).

For a higher-quality later benchmark, compare
`givia/whisper-large-v3-turbo-persian` (CC-BY-4.0; attribution required).
Its model card reports a mean WER of 12.6 across its short evaluation sets,
with explicit caveats about training-domain overlap and domain-specific
performance. The Taraneh family provides MIT-licensed Persian Whisper
checkpoints; WMedium/Large report stronger benchmark results but require
substantially more storage and compute. These are candidate evaluations,
not a guarantee of accuracy on this product's narration.

Before production, benchmark at least 30 consented Persian clips covering
formal narration, conversational speech, legal vocabulary, names, silence,
music and varied microphones. Measure normalized WER/CER, hallucination on
silence, timing drift, CPU/RAM and real-time factor. Human review remains
required for legal content and subtitles.

## API

`POST /api/v1/quality/speech/assets/{asset_id}/transcribe`

Requires authentication and an audio asset owned by the caller. Returns
a transcript, segment timestamps and the existing Persian speech-quality
preflight report. ASR output is explicitly marked unverified.
