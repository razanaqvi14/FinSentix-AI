import io
import time

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.nlp.inference import StatementAnalysis


def fake_analyzer(texts, progress):
    """Deterministic stand-in for the real models, keyed off simple words."""
    results = []
    for i, text in enumerate(texts):
        lowered = text.lower()
        if any(word in lowered for word in ("record", "grew", "growth", "strong")):
            sentiment, score = "Positive", 0.8
        elif any(word in lowered for word in ("decline", "lower", "headwind", "down")):
            sentiment, score = "Negative", -0.7
        else:
            sentiment, score = "Neutral", 0.0
        results.append(
            StatementAnalysis(
                sentiment=sentiment,
                confidence=0.9,
                score=score,
                emotion="joy" if sentiment == "Positive" else "neutral",
                focus_areas=["Apple"] if "apple" in lowered else [],
            )
        )
        progress((i + 1) / len(texts), "Scoring sentiment")
    return results


def make_client(tmp_path, analyzer=fake_analyzer, **settings):
    config = Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        preload_models=False,
        **settings,
    )
    return TestClient(create_app(config, analyzer=analyzer))


@pytest.fixture
def client(tmp_path):
    with make_client(tmp_path) as test_client:
        yield test_client


def wait_for_analysis(client, transcript_id, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get(f"/api/transcripts/{transcript_id}").json()
        if body["status"] in ("done", "failed"):
            return body
        time.sleep(0.05)
    raise AssertionError(f"analysis didn't finish within {timeout}s: {body}")


def docx_file(paragraphs):
    document = Document()
    for text in paragraphs:
        document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    buffer.seek(0)
    return buffer


SMALL_TRANSCRIPT = [
    "Example Corp Q3 2026 Earnings Call",
    "Company Participants",
    "Jane Doe - Chief Executive Officer - Retail",
    "",
    "Conference Call Participants",
    "Jean-Pierre Martin - Big Bank",
    "Jane Doe",
    "Our revenue grew twenty percent this quarter driven by record demand.",
    "Jean-Pierre Martin",
    "Can you talk about margins in the European market next year?",
    "Operator",
    "Our next question comes from the line of someone at a large investment bank.",
]
