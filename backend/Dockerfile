# Stage 1: download the Hugging Face models and export them to int8 ONNX.
# PyTorch is only needed here and doesn't end up in the final image.
FROM python:3.12-slim AS models

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build
COPY requirements-export.txt .
RUN pip install -r requirements-export.txt
COPY scripts/export_models.py .
RUN python export_models.py /models


# Stage 2: the API.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MODELS_DIR=/opt/models/onnx \
    NLTK_DATA=/opt/models/nltk_data

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt \
    && python -c "import nltk; [nltk.download(p, download_dir='/opt/models/nltk_data', quiet=True) for p in ('punkt', 'punkt_tab', 'stopwords')]"

COPY --from=models /models /opt/models/onnx

RUN useradd --create-home --uid 1000 app && chown app:app /app
USER app

COPY --chown=app:app app ./app

# Make glibc hand freed memory back to the OS, so each model's memory is
# released after its stage. Brings the peak from ~500 MB to ~400 MB, under
# Render's free 512 MB.
ENV MALLOC_ARENA_MAX=2 \
    MALLOC_TRIM_THRESHOLD_=65536 \
    PORT=8000
EXPOSE 8000

# One worker on purpose: each worker would load its own copy of the models.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
