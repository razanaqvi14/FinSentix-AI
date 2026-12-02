"""Text normalisation used to decide which sentences are worth analysing.

The models always see the original sentence; cleaning only feeds the
"is this sentence substantial?" filter and the focus-area tidy-up.
"""

import re
from functools import lru_cache

import nltk
from nltk.corpus import stopwords

NLTK_RESOURCES = {
    "punkt": "tokenizers/punkt",
    "punkt_tab": "tokenizers/punkt_tab",
    "stopwords": "corpora/stopwords",
}

# Call boilerplate that carries no sentiment. Apostrophes are straight
# because clean_text normalises curly ones before matching.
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


def ensure_nltk_data():
    """Download the NLTK data we need, only if it's missing."""
    for package, path in NLTK_RESOURCES.items():
        try:
            nltk.data.find(path)
        except LookupError:
            nltk.download(package, quiet=True)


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


def trim_stopwords(text):
    """Drop stopwords from the start and end only: "the December quarter" ->
    "December quarter", while "U.S." and "Bank of America" stay whole."""
    words = set(stopwords.words("english"))
    tokens = text.split()
    while tokens and tokens[0].lower() in words:
        tokens.pop(0)
    while tokens and tokens[-1].lower() in words:
        tokens.pop()
    return " ".join(tokens)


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
