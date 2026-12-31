FROM debian:bookworm-slim AS whisper-builder
ARG WHISPER_CPP_COMMIT=c331e9ca30b539cb5104150cabd654b6d6cd011c
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates cmake build-essential git \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN git init \
    && git remote add origin https://github.com/ggml-org/whisper.cpp.git \
    && git fetch --depth 1 origin ${WHISPER_CPP_COMMIT} \
    && git checkout FETCH_HEAD \
    && git submodule update --init --recursive
RUN cmake -B build -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_EXAMPLES=ON -DBUILD_SHARED_LIBS=OFF \
    && cmake --build build --config Release --target whisper-cli -j2

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-noto-core \
    && printf '1\\n00:00:00,000 --> 00:00:00,500\\nسلام\\n' > /tmp/subtitle-smoke.srt \
    && ffmpeg -hide_banner -loglevel error -f lavfi -i color=c=black:s=320x240:d=1 -vf "subtitles=/tmp/subtitle-smoke.srt:charenc=UTF-8:force_style='FontName=Noto Sans Arabic,FontSize=18'" -frames:v 1 -f null - \
    && rm -f /tmp/subtitle-smoke.srt \
    && rm -rf /var/lib/apt/lists/* \
    && addgroup --system app \
    && adduser --system --ingroup app app \
    && mkdir -p /data/media /models \
    && chown -R app:app /data
COPY --from=whisper-builder /src/build/bin/whisper-cli /usr/local/bin/whisper-cli
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./alembic.ini
USER app
EXPOSE 8000
CMD ["sh","-c","alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
