import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.api.transcripts import SAMPLE_PATH
from app.nlp.cleaning import clean_text, trim_stopwords
from app.nlp.parsing import TranscriptFormatError, parse_transcript
from tests.conftest import SMALL_TRANSCRIPT, docx_file

BACKEND_DIR = Path(__file__).resolve().parent.parent


def test_sample_transcript_matches_research_output():
    parsed = parse_transcript(SAMPLE_PATH)

    assert parsed.title == "Apple Inc. (AAPL) Q1 2025 Earnings Call Transcript"
    # Same 336 sentences the notebooks produced.
    assert len(parsed.statements) == 336
    roles = {s.role for s in parsed.statements}
    assert roles == {
        "Director, Investor Relations",
        "Chief Executive Officer",
        "Chief Financial Officer",
        "Analyst",
        "Operator",
    }


def test_one_entry_per_paragraph_hyphenated_names_and_dashed_roles():
    parsed = parse_transcript(docx_file(SMALL_TRANSCRIPT))

    by_speaker = {s.speaker: s.role for s in parsed.statements}
    assert by_speaker == {
        "Jane Doe": "Chief Executive Officer - Retail",
        "Jean-Pierre Martin": "Analyst",
        "Operator": "Operator",
    }
    assert parsed.title == "Example Corp Q3 2026 Earnings Call"


@pytest.mark.parametrize(
    ("file", "message"),
    [
        (io.BytesIO(b"not a zip file"), "couldn't be opened"),
        (docx_file(["Hello", "Some text here."]), "Couldn't find"),
        (
            docx_file(["Company Participants", "Jane Doe - CEO", "Body text only, no speakers."]),
            "no speaker sections",
        ),
    ],
)
def test_malformed_documents_raise_readable_errors(file, message):
    with pytest.raises(TranscriptFormatError, match=message):
        parse_transcript(file)


def test_curly_apostrophe_filler_phrases_are_removed():
    assert clean_text("Let’s move on to revenue growth numbers") == "revenue growth numbers"


def test_multi_word_fillers_win_over_their_first_word():
    assert clean_text("As far as I know margins expanded nicely") == "margins expanded nicely"


@pytest.mark.parametrize(
    ("entity", "expected"),
    [
        ("U.S.", "U.S."),  # "s" is an NLTK stopword; it used to come out as "U.."
        ("the December quarter", "December quarter"),
        ("Bank of America", "Bank of America"),
        ("the", ""),
    ],
)
def test_entity_trimming_only_touches_the_edges(entity, expected):
    assert trim_stopwords(entity) == expected


def test_cleaning_is_identical_across_hash_seeds():
    code = (
        "from app.nlp.cleaning import clean_text;"
        "print(clean_text('As far as we know, it was, of course, an all-time record quarter.'))"
    )
    outputs = {
        subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            cwd=BACKEND_DIR,
            env={**os.environ, "PYTHONHASHSEED": seed},
            check=True,
        ).stdout
        for seed in ("0", "1", "4242")
    }
    assert len(outputs) == 1
