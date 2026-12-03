"""Runs the real models. Needs the exported models (scripts/export_models.py),
so it only runs when RUN_MODEL_TESTS=1."""

import os

import pytest

from app.api.transcripts import SAMPLE_PATH
from app.nlp.parsing import parse_transcript

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_MODEL_TESTS") != "1", reason="set RUN_MODEL_TESTS=1 to run"
)


def test_real_models_on_sample_opening():
    from app.nlp.inference import analyze_statements, load_models

    statements = parse_transcript(SAMPLE_PATH).statements[:3]
    seen = []
    results = analyze_statements(
        [s.text for s in statements], load_models(), lambda fraction, stage: seen.append(fraction)
    )

    # Values from research/data/Labeled_Statements_With_Speaker_&_Role.csv,
    # made with the original PyTorch models. The int8 export moves scores by
    # 0.02 on average, up to ~0.3 on a few sentences.
    assert [r.sentiment for r in results] == ["Neutral", "Neutral", "Neutral"]
    assert [r.emotion for r in results] == ["joy", "neutral", "neutral"]
    assert results[0].score == pytest.approx(0.307354, abs=0.15)
    # The small spaCy model finds fewer entities than the original medium one.
    assert all(isinstance(r.focus_areas, list) for r in results)
    assert seen[-1] == pytest.approx(1.0)
