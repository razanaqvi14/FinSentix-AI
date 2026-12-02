FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/models/huggingface \
    NLTK_DATA=/opt/models/nltk_data

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /opt/models \
    && chown app:app /opt/models
USER app

# Bake the models into the image (~750 MB) so containers start without
# downloading anything. This layer is cached until requirements.txt changes.
RUN python -c "import nltk; [nltk.download(p, quiet=True) for p in ('punkt', 'punkt_tab', 'stopwords')]" \
    && python -c "from transformers import AutoTokenizer, AutoModelForSequenceClassification as M; \
[(AutoTokenizer.from_pretrained(n), M.from_pretrained(n)) for n in ('ProsusAI/finbert', 'j-hartmann/emotion-english-distilroberta-base')]"

COPY --chown=app:app app ./app

# Never reach out to Hugging Face at runtime; everything is in the image.
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    PORT=8000

EXPOSE 8000

# One worker on purpose: each worker would load its own copy of the models.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
