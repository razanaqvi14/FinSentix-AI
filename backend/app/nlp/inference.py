"""Sentiment, emotion and focus-area models.

FinBERT and the emotion model run as mostly-int8 ONNX files on onnxruntime
(made by scripts/export_models.py). Each model is loaded only for its own
stage of an analysis and dropped afterwards, so only one is in memory at a
time. Together that keeps the API within Render's free 512 MB.
"""

import gc
import json
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort
import spacy
from tokenizers import Tokenizer

from app.nlp.cleaning import trim_stopwords

# Where export_models.py put the models. The Docker image sets MODELS_DIR;
# outside Docker it defaults to backend/models.
MODELS_DIR = Path(os.environ.get("MODELS_DIR", Path(__file__).resolve().parents[2] / "models"))
SPACY_MODEL_NAME = "en_core_web_sm"
# Only the entity recognizer is used; skipping the rest saves memory and time.
SPACY_UNUSED_PIPES = ["tagger", "parser", "attribute_ruler", "lemmatizer", "senter"]

# Small batches keep peak memory low: one long statement pads its whole batch.
BATCH_SIZE = 8
# Render's free plan has a fraction of one CPU, where extra threads only add
# overhead. Raise it when running on a bigger machine.
INFERENCE_THREADS = int(os.environ.get("INFERENCE_THREADS", "1"))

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
    session: ort.InferenceSession
    tokenizer: Tokenizer
    labels: list[str]
    input_names: set[str]


@dataclass
class Models:
    """Where the models live. Each method loads a fresh copy."""

    directory: Path

    def sentiment(self):
        return _load_classifier(self.directory / "sentiment")

    def emotion(self):
        return _load_classifier(self.directory / "emotion")

    def ner(self):
        return spacy.load(SPACY_MODEL_NAME, exclude=SPACY_UNUSED_PIPES)


@dataclass
class StatementAnalysis:
    sentiment: str
    confidence: float
    score: float
    emotion: str
    focus_areas: list[str]


def _load_classifier(directory):
    meta = json.loads((directory / "meta.json").read_text())
    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tokenizer.enable_truncation(meta["max_length"])
    tokenizer.enable_padding(pad_id=meta["pad_id"], pad_token=meta["pad_token"])

    options = ort.SessionOptions()
    options.intra_op_num_threads = INFERENCE_THREADS
    options.inter_op_num_threads = 1
    # The arena keeps memory from the largest batch for good; without it,
    # memory goes back after each batch.
    options.enable_cpu_mem_arena = False
    session = ort.InferenceSession(
        str(directory / "model.onnx"), options, providers=["CPUExecutionProvider"]
    )
    return Classifier(
        session=session,
        tokenizer=tokenizer,
        labels=meta["labels"],
        input_names={i.name for i in session.get_inputs()},
    )


def load_models(models_dir=MODELS_DIR):
    models_dir = Path(models_dir)
    if not (models_dir / "sentiment" / "model.onnx").exists():
        raise FileNotFoundError(
            f"No models in {models_dir}. Run: python scripts/export_models.py {models_dir}"
        )
    return Models(models_dir)


class ModelRegistry:
    """Checks the models once, on first use, and shares them across threads."""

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


def _softmax(logits):
    exp = np.exp(logits - logits.max(axis=-1, keepdims=True))
    return exp / exp.sum(axis=-1, keepdims=True)


def _predict_probabilities(classifier, texts, report):
    """Class probabilities per text, one row per text in the original order."""
    # Batching texts of similar length means far less padding, which is most
    # of the speed-up on a slow CPU.
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    probabilities = np.empty((len(texts), len(classifier.labels)), dtype=np.float32)
    for start in range(0, len(order), BATCH_SIZE):
        batch = order[start : start + BATCH_SIZE]
        encodings = classifier.tokenizer.encode_batch([texts[i] for i in batch])
        inputs = {
            "input_ids": np.array([e.ids for e in encodings], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in encodings], dtype=np.int64),
            "token_type_ids": np.array([e.type_ids for e in encodings], dtype=np.int64),
        }
        inputs = {name: value for name, value in inputs.items() if name in classifier.input_names}
        (logits,) = classifier.session.run(["logits"], inputs)
        probabilities[batch] = _softmax(logits)
        report(min(start + BATCH_SIZE, len(texts)) / len(texts))
    return probabilities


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
    classifier = models.sentiment()
    probabilities = _predict_probabilities(classifier, texts, report)
    names = [name.lower() for name in classifier.labels]
    confidences = probabilities.max(axis=-1)
    scores = probabilities[:, names.index("positive")] - probabilities[:, names.index("negative")]
    sentiments = [names[i].capitalize() for i in probabilities.argmax(axis=-1)]
    del classifier
    gc.collect()

    report = _span_reporter(progress, _EMOTION_SPAN, "Detecting emotions")
    report(0.0)
    classifier = models.emotion()
    probabilities = _predict_probabilities(classifier, texts, report)
    names = classifier.labels
    emotions = [names[i] for i in probabilities.argmax(axis=-1)]
    del classifier
    gc.collect()

    report = _span_reporter(progress, _FOCUS_SPAN, "Extracting focus areas")
    report(0.0)
    focus_areas = []
    for doc in models.ner().pipe(texts, batch_size=BATCH_SIZE):
        focus_areas.append(_focus_areas(doc))
        report(len(focus_areas) / len(texts))

    return [
        StatementAnalysis(
            sentiment=sentiment,
            confidence=float(confidence),
            score=float(score),
            emotion=emotion,
            focus_areas=areas,
        )
        for sentiment, confidence, score, emotion, areas in zip(
            sentiments, confidences, scores, emotions, focus_areas
        )
    ]
