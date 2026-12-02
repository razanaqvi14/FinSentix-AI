"""Sentiment, emotion and focus-area models."""

import threading
from collections.abc import Callable
from dataclasses import dataclass

import spacy
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from app.nlp.cleaning import trim_stopwords

SENTIMENT_MODEL_NAME = "ProsusAI/finbert"
EMOTION_MODEL_NAME = "j-hartmann/emotion-english-distilroberta-base"
SPACY_MODEL_NAME = "en_core_web_md"

BATCH_SIZE = 32

RELEVANT_ENTITIES = {
    "ORG",
    "MONEY",
    "PERCENT",
    "CARDINAL",
    "GPE",
    "DATE",
    "EVENT",
    "PRODUCT",
    "LAW",
}

# Share of the progress bar each stage takes, roughly by how long it runs.
_SENTIMENT_SPAN = (0.0, 0.45)
_EMOTION_SPAN = (0.45, 0.85)
_FOCUS_SPAN = (0.85, 1.0)

ProgressCallback = Callable[[float, str], None]


@dataclass
class Classifier:
    tokenizer: object
    model: object

    @property
    def labels(self):
        config = self.model.config
        return [config.id2label[i] for i in range(config.num_labels)]


@dataclass
class Models:
    sentiment: Classifier
    emotion: Classifier
    ner: object


@dataclass
class StatementAnalysis:
    sentiment: str
    confidence: float
    score: float
    emotion: str
    focus_areas: list[str]


def _load_classifier(name):
    tokenizer = AutoTokenizer.from_pretrained(name)
    model = AutoModelForSequenceClassification.from_pretrained(name)
    model.eval()
    return Classifier(tokenizer, model)


def load_models():
    return Models(
        sentiment=_load_classifier(SENTIMENT_MODEL_NAME),
        emotion=_load_classifier(EMOTION_MODEL_NAME),
        ner=spacy.load(SPACY_MODEL_NAME),
    )


class ModelRegistry:
    """Loads the models once, on first use, and shares them across threads."""

    def __init__(self, loader=load_models):
        self._loader = loader
        self._lock = threading.Lock()
        self._models = None

    @property
    def loaded(self):
        return self._models is not None

    def get(self):
        with self._lock:
            if self._models is None:
                self._models = self._loader()
            return self._models


def _span_reporter(progress, span, message):
    start, end = span

    def report(fraction):
        progress(start + (end - start) * fraction, message)

    return report


def _predict_probabilities(classifier, texts, report):
    """Class probabilities per text, computed in batches to bound memory."""
    batches = []
    with torch.no_grad():
        for start in range(0, len(texts), BATCH_SIZE):
            inputs = classifier.tokenizer(
                texts[start : start + BATCH_SIZE],
                return_tensors="pt",
                padding=True,
                truncation=True,
            )
            batches.append(torch.softmax(classifier.model(**inputs).logits, dim=-1))
            report(min(start + BATCH_SIZE, len(texts)) / len(texts))
    return torch.cat(batches)


def _focus_areas(doc):
    entities = (
        trim_stopwords(ent.text) for ent in doc.ents if ent.label_ in RELEVANT_ENTITIES
    )
    return [entity for entity in entities if entity]


def analyze_statements(texts, models, progress: ProgressCallback | None = None):
    """Run every model over the texts and return one result per text."""
    if not texts:
        return []
    progress = progress or (lambda fraction, message: None)

    report = _span_reporter(progress, _SENTIMENT_SPAN, "Scoring sentiment")
    report(0.0)
    probabilities = _predict_probabilities(models.sentiment, texts, report)
    names = [name.lower() for name in models.sentiment.labels]
    confidence, predicted = probabilities.max(dim=-1)
    scores = probabilities[:, names.index("positive")] - probabilities[:, names.index("negative")]
    sentiments = [names[i].capitalize() for i in predicted.tolist()]

    report = _span_reporter(progress, _EMOTION_SPAN, "Detecting emotions")
    report(0.0)
    probabilities = _predict_probabilities(models.emotion, texts, report)
    names = models.emotion.labels
    emotions = [names[i] for i in probabilities.argmax(dim=-1).tolist()]

    report = _span_reporter(progress, _FOCUS_SPAN, "Extracting focus areas")
    report(0.0)
    focus_areas = []
    for doc in models.ner.pipe(texts, batch_size=BATCH_SIZE):
        focus_areas.append(_focus_areas(doc))
        report(len(focus_areas) / len(texts))

    return [
        StatementAnalysis(
            sentiment=sentiment,
            confidence=conf,
            score=score,
            emotion=emotion,
            focus_areas=areas,
        )
        for sentiment, conf, score, emotion, areas in zip(
            sentiments, confidence.tolist(), scores.tolist(), emotions, focus_areas
        )
    ]
