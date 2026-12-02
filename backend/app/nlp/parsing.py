"""Turn a .docx earnings-call transcript into speaker-attributed sentences."""

import re
from dataclasses import dataclass, field

from docx import Document
from nltk.tokenize import sent_tokenize

from app.nlp.cleaning import clean_text, ensure_nltk_data

COMPANY_HEADING = "Company Participants"
ANALYST_HEADING = "Conference Call Participants"
OPERATOR = "Operator"
ANALYST_ROLE = "Analyst"
MIN_CLEANED_WORDS = 3
MAX_TITLE_LENGTH = 300

# "Name - Role" separator: a hyphen or dash with spaces around it, so
# hyphenated names such as "Jean-Pierre" stay whole.
_ENTRY_SEPARATOR = re.compile(r"\s+[-–—]\s+")


class TranscriptFormatError(ValueError):
    """The document doesn't follow the expected transcript layout."""


@dataclass
class ParsedStatement:
    speaker: str
    role: str
    text: str


@dataclass
class ParsedTranscript:
    title: str | None
    statements: list[ParsedStatement] = field(default_factory=list)


def _split_entry(line):
    """Split "Name - Role" into (name, role), or return None if it isn't one."""
    parts = _ENTRY_SEPARATOR.split(line.strip(), maxsplit=1)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        return None
    return parts[0].strip(), parts[1].strip()


def _heading_index(paragraphs, heading):
    wanted = heading.casefold()
    return next((i for i, text in enumerate(paragraphs) if text.casefold() == wanted), None)


def _read_participants(paragraphs, heading):
    """Return the (name, detail) pairs listed under a heading.

    Entries may share one paragraph (separated by line breaks) or sit one per
    paragraph. The list ends at the first line that isn't "Name - Detail",
    which is normally the next heading or the first speaker's name.
    """
    index = _heading_index(paragraphs, heading)
    if index is None:
        return []

    entries = []
    for text in paragraphs[index + 1 :]:
        for line in text.split("\n"):
            if not line.strip():
                continue
            entry = _split_entry(line)
            if entry is None:
                return entries
            entries.append(entry)
    return entries


def _find_title(paragraphs):
    """The first line of the document, if it comes before the participant lists."""
    headings = [
        i
        for i in (_heading_index(paragraphs, COMPANY_HEADING), _heading_index(paragraphs, ANALYST_HEADING))
        if i is not None
    ]
    end = min(headings) if headings else len(paragraphs)
    title = next((text for text in paragraphs[:end] if text), None)
    return title[:MAX_TITLE_LENGTH] if title else None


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
    """Parse a .docx file (path or file-like) into substantial sentences.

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
            f'Couldn\'t find a "{COMPANY_HEADING}" or "{ANALYST_HEADING}" list. '
            'Participants should be listed as "Name - Role" lines under one of '
            "those headings."
        )

    # Company roles take precedence over "Analyst" if a name is in both lists.
    roles = {OPERATOR: OPERATOR}
    roles.update({name: ANALYST_ROLE for name in analysts})
    roles.update(company)

    sentences = [
        ParsedStatement(speaker=speaker, role=roles[speaker], text=sentence)
        for speaker, statement in _extract_dialogues(paragraphs, roles)
        for sentence in sent_tokenize(statement)
    ]
    if not sentences:
        raise TranscriptFormatError(
            "Found the participant lists, but no speaker sections. Each "
            "speaker's name should be on its own line before what they said."
        )

    statements = [
        statement
        for statement in sentences
        if len(clean_text(statement.text).split()) >= MIN_CLEANED_WORDS
    ]
    if not statements:
        raise TranscriptFormatError(
            "No statements were long enough to analyse after removing filler words."
        )

    return ParsedTranscript(title=_find_title(paragraphs), statements=statements)
