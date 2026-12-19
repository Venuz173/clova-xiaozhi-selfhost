FROM python:3.10-slim-bookworm
WORKDIR /opt/xiaozhi-server
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg libopus0 curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY server/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt onnxruntime
# Silero VAD model: take only the .onnx from the silero-vad wheel (no torch;
# the server runs VAD through onnxruntime). Place it where the provider
# expects it (models/snakers4_silero-vad/src/silero_vad/data/).
RUN pip download --no-cache-dir --no-deps -d /tmp/sv silero-vad==6.1.0 && \
    mkdir -p models/snakers4_silero-vad/src/silero_vad/data && \
    python -c "import zipfile,glob; z=zipfile.ZipFile(glob.glob('/tmp/sv/*.whl')[0]); n=[x for x in z.namelist() if x.endswith('silero_vad.onnx')][0]; open('models/snakers4_silero-vad/src/silero_vad/data/silero_vad.onnx','wb').write(z.read(n))" && \
    rm -rf /tmp/sv
COPY server/ ./
RUN mkdir -p tmp data && useradd -m -u 10001 xiaozhi && chown -R xiaozhi:xiaozhi /opt/xiaozhi-server
USER xiaozhi
EXPOSE 8000 8003
CMD ["python", "app.py"]
