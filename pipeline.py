"""Transcript parsing, cleaning and model inference.

Kept free of Streamlit so the same code can be imported by the app, the
notebooks and tests.
"""

import re
from functools import lru_cache

import nltk
import pandas as pd
import spacy
import torch
from docx import Document
from nltk.corpus import stopwords
from nltk.tokenize import sent_tokenize
from transformers import AutoModelForSequenceClassification, AutoTokenizer

SENTIMENT_MODEL_NAME = "ProsusAI/finbert"
EMOTION_MODEL_NAME = "j-hartmann/emotion-english-distilroberta-base"
SPACY_MODEL_NAME = "en_core_web_md"

BATCH_SIZE = 32
MIN_CLEANED_WORDS = 3

COMPANY_HEADING = "Company Participants"
ANALYST_HEADING = "Conference Call Participants"
OPERATOR = "Operator"

NLTK_RESOURCES = {
    "punkt": "tokenizers/punkt",
    "punkt_tab": "tokenizers/punkt_tab",
    "stopwords": "corpora/stopwords",
}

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

# Call boilerplate that carries no sentiment. Used only to decide whether a
# sentence is substantial enough to keep; the models still see the original
# sentence. Apostrophes are straight because clean_text normalises curly ones
# before matching.
FILLER_PHRASES = [
    "um", "uh", "okay", "well", "you know", "i mean", "like", "think",
    "question", "questions", "so", "actually", "basically", "just", "right",
    "sure", "yeah", "yep", "nope", "great", "thanks", "thank you",
    "good morning", "good afternoon", "good evening", "ladies and gentlemen",
    "everyone", "folks", "team", "welcome", "pleasure", "appreciate",
    "introduction", "moving on", "next slide", "let's move on", "let's begin",
    "let's get started", "first of all", "secondly", "last but not least",
    "before we start", "before we begin", "without further ado",
    "i'd like to", "we'd like to", "going forward", "as you can see",
    "as mentioned earlier", "as we discussed", "as previously stated",
    "as i said", "as we said", "again", "also", "furthermore", "moreover",
    "in addition", "of course", "obviously", "clearly", "frankly", "honestly",
    "to be honest", "to be frank", "to be clear", "as far as i know",
    "as far as we know", "our perspective", "our standpoint",
    "to some extent", "at the end of the day", "bottom line", "high level",
    "big picture", "to wrap up", "to summarize", "in conclusion",
    "in summary", "before i hand it over", "before we wrap up",
    "any questions", "do you have any questions", "q&a",
    "let's take questions", "moving to the next question", "let me check",
    "we will get back to you", "we will follow up", "circle back",
    "touch base", "take this offline", "offline discussion", "follow-up",
    "let's revisit", "we are looking into it", "we are working on it",
    "stay tuned", "more details to come",
    "we don't have that information right now", "i don't have that data",
    "good question", "great question", "let me clarify", "let me add",
    "if i may", "if you will", "if you look at", "when you think about it",
    "at this point in time", "right now", "currently", "as of now",
    "in terms of", "with respect to", "regarding", "pertaining to",
    "relative to", "looking at", "focusing on", "from a standpoint of",
    "from a perspective of", "from an angle of", "talking about",
    "discussing", "speaking of", "with that said", "having said that",
    "on that note", "before i forget", "one more thing", "please",
    "operator",
]

# "Name - Role" separator: a hyphen or dash with spaces around it, so
# hyphenated names such as "Jean-Pierre" stay whole.
_ENTRY_SEPARATOR = re.compile(r"\s+[-–—]\s+")


class TranscriptFormatError(ValueError):
    """The document doesn't follow the expected transcript layout."""


def ensure_nltk_data():
    """Download the NLTK data the pipeline needs, only if it's missing."""
    for package, path in NLTK_RESOURCES.items():
        try:
            nltk.data.find(path)
        except LookupError:
            nltk.download(package, quiet=True)


# ---------------------------------------------------------------- cleaning


@lru_cache(maxsize=None)
def _stopword_pattern(include_fillers):
    words = set(stopwords.words("english"))
    if include_fillers:
        words |= set(FILLER_PHRASES)
    # Longest first, so a phrase wins over its own first word ("as far as i
    # know" before "as"); sorted, so the regex is identical on every run.
    ordered = sorted(words, key=lambda word: (-len(word), word))
    return re.compile(
        r"\b(?:" + "|".join(re.escape(word) for word in ordered) + r")\b",
        flags=re.IGNORECASE,
    )


def remove_stopwords(text, include_fillers=False):
    cleaned = _stopword_pattern(include_fillers).sub("", text)
    return " ".join(cleaned.split())


def normalize_apostrophes(text):
    return re.sub("[‘’]", "'", text)


def clean_text(text):
    text = text.lower()
    text = re.sub(r"\bapple intelligence\b", "appleintelligence", text)
    text = re.sub(r"\byear-over-year\b", "yearoveryear", text)
    text = re.sub(r"\ball-time\b", "alltime", text)
    text = re.sub(r"\ball-in-one\b", "allinone", text)
    text = re.sub(r"(?<!\w)(u\.s\.)(?!\w)", "unitedstates", text)
    text = re.sub(r"(?<!\w)(u\.k\.)(?!\w)", "unitedkingdom", text)
    text = re.sub(r"(?<!\w)(i\.e\.)(?!\w)", "that is", text)
    text = re.sub(r"\biphone (1[0-6]|[1-9])\b", lambda m: f"iphone{m.group(1)}", text)
    text = normalize_apostrophes(text)
    text = remove_stopwords(text, include_fillers=True)
    text = re.sub(r"[^\w\s%$.]", "", text)
    text = re.sub(r"\.$", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# ----------------------------------------------------------------- parsing


def _split_entry(line):
    """Split "Name - Role" into (name, role), or return None if it isn't one."""
    parts = _ENTRY_SEPARATOR.split(line.strip(), maxsplit=1)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        return None
    return parts[0].strip(), parts[1].strip()


def _read_participants(paragraphs, heading):
    """Return the (name, detail) pairs listed under a heading.

    Entries may share one paragraph (separated by line breaks) or sit one per
    paragraph. The list ends at the first line that isn't "Name - Detail",
    which is normally the next heading or the first speaker's name.
    """
    wanted = heading.casefold()
    start = next(
        (i + 1 for i, text in enumerate(paragraphs) if text.casefold() == wanted),
        None,
    )
    if start is None:
        return []

    entries = []
    for text in paragraphs[start:]:
        for line in text.split("\n"):
            if not line.strip():
                continue
            entry = _split_entry(line)
            if entry is None:
                return entries
            entries.append(entry)
    return entries


def _extract_dialogues(paragraphs, speakers):
    """Group paragraphs under the speaker name that precedes them."""
    dialogues = []
    current_speaker = None
    current_lines = []

    def flush():
        if current_speaker and current_lines:
            dialogues.append((current_speaker, " ".join(current_lines)))

    for text in paragraphs:
        if text in speakers:
            flush()
            current_speaker = text
            current_lines = []
        elif text:
            current_lines.append(text)
    flush()
    return dialogues


def parse_transcript(file):
    """Turn a .docx transcript into one row per substantial sentence.

    Raises TranscriptFormatError with a user-facing message when the file
    can't be read or doesn't follow the expected layout.
    """
    ensure_nltk_data()

    try:
        document = Document(file)
    except Exception as exc:
        raise TranscriptFormatError(
            "This file couldn't be opened as a Word document (.docx)."
        ) from exc

    paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs]

    company = dict(_read_participants(paragraphs, COMPANY_HEADING))
    analysts = [name for name, _ in _read_participants(paragraphs, ANALYST_HEADING)]
    if not company and not analysts:
        raise TranscriptFormatError(
            f'Couldn\'t find a "{COMPANY_HEADING}" or "{ANALYST_HEADING}" '
            'list. The transcript should list participants as '
            '"Name - Role" lines under one of those headings.'
        )

    # Company roles take precedence over "Analyst", as in the original logic.
    roles = {OPERATOR: OPERATOR}
    roles.update({name: "Analyst" for name in analysts})
    roles.update(company)

    rows = [
        {"Speaker": speaker, "Role": roles[speaker], "Statement": sentence}
        for speaker, statement in _extract_dialogues(paragraphs, roles)
        for sentence in sent_tokenize(statement)
    ]
    if not rows:
        raise TranscriptFormatError(
            "Found the participant lists, but no speaker sections. Each "
            "speaker's name should be on its own line before what they said."
        )

    df = pd.DataFrame(rows, columns=["Speaker", "Role", "Statement"])
    substantial = df["Statement"].map(
        lambda sentence: len(clean_text(sentence).split()) >= MIN_CLEANED_WORDS
    )
    df = df[substantial].reset_index(drop=True)
    if df.empty:
        raise TranscriptFormatError(
            "No statements were long enough to analyze after removing filler words."
        )
    return df


# --------------------------------------------------------------- inference


def load_classifier(model_name):
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForSequenceClassification.from_pretrained(model_name)
    model.eval()
    return tokenizer, model


def load_sentiment_model():
    return load_classifier(SENTIMENT_MODEL_NAME)


def load_emotion_model():
    return load_classifier(EMOTION_MODEL_NAME)


def load_ner_model():
    return spacy.load(SPACY_MODEL_NAME)


def _predict_probabilities(classifier, texts):
    """Class probabilities per text, computed in batches to bound memory."""
    tokenizer, model = classifier
    batches = []
    with torch.no_grad():
        for start in range(0, len(texts), BATCH_SIZE):
            inputs = tokenizer(
                texts[start : start + BATCH_SIZE],
                return_tensors="pt",
                padding=True,
                truncation=True,
            )
            batches.append(torch.softmax(model(**inputs).logits, dim=-1))
    return torch.cat(batches)


def _label_names(model):
    return [model.config.id2label[i] for i in range(model.config.num_labels)]


def _focus_areas(doc):
    entities = [
        remove_stopwords(ent.text)
        for ent in doc.ents
        if ent.label_ in RELEVANT_ENTITIES
    ]
    entities = [entity for entity in entities if entity]
    return ", ".join(entities) if entities else "No Strategic Focus Areas"


def analyze(df, sentiment_classifier, emotion_classifier, nlp, progress=None):
    """Return a copy of df with sentiment, emotion and focus-area columns.

    progress, if given, is called as progress(fraction_done, message).
    """
    report = progress or (lambda fraction, message: None)
    statements = df["Statement"].tolist()
    result = df.copy()

    report(0.0, "Scoring sentiment...")
    probabilities = _predict_probabilities(sentiment_classifier, statements)
    names = [name.lower() for name in _label_names(sentiment_classifier[1])]
    confidence, predicted = probabilities.max(dim=-1)
    result["Sentiment Label"] = [names[i].capitalize() for i in predicted.tolist()]
    result["Confidence Rate"] = confidence.tolist()
    result["Sentiment Score"] = (
        probabilities[:, names.index("positive")]
        - probabilities[:, names.index("negative")]
    ).tolist()

    report(0.4, "Detecting emotions...")
    probabilities = _predict_probabilities(emotion_classifier, statements)
    names = _label_names(emotion_classifier[1])
    result["Emotion"] = [names[i] for i in probabilities.argmax(dim=-1).tolist()]

    report(0.8, "Extracting strategic focus areas...")
    result["Strategic Focus Areas"] = [
        _focus_areas(doc) for doc in nlp.pipe(statements, batch_size=BATCH_SIZE)
    ]

    report(1.0, "Done")
    return result
