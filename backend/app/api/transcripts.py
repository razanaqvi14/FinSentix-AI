import csv
import io
import re
import secrets
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Statement, Transcript, TranscriptStatus
from app.nlp.parsing import TranscriptFormatError, parse_transcript
from app.schemas import Health, StatementOut, TranscriptSummary

SAMPLE_PATH = Path(__file__).resolve().parent.parent / "sample" / "apple-q1-2025.docx"
SAMPLE_FILENAME = "sample-transcript.docx"
DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
HISTORY_LIMIT = 200

# Same columns as the original Streamlit export, so the Power BI report in
# research/ keeps working with downloaded CSVs.
CSV_COLUMNS = [
    "Speaker",
    "Role",
    "Statement",
    "Sentiment Label",
    "Confidence Rate",
    "Sentiment Score",
    "Emotion",
    "Strategic Focus Areas",
]

def require_api_key(request: Request):
    """When API_KEY is set, only callers that send it (the website) get in.

    The API has a public URL in production, so without this anyone could
    upload files or delete transcripts by calling it directly.
    """
    expected = request.app.state.settings.api_key
    if not expected:
        return
    supplied = request.headers.get("x-api-key", "")
    if not secrets.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or wrong API key.")


# Health stays open so hosting platforms and uptime checks can reach it.
public_router = APIRouter(prefix="/api")
router = APIRouter(prefix="/api", dependencies=[Depends(require_api_key)])


def get_session(request: Request):
    with request.app.state.session_factory() as session:
        yield session


def _get_transcript(session, transcript_id):
    transcript = session.get(Transcript, transcript_id)
    if transcript is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transcript not found.")
    return transcript


def _create_transcript(request, session, file, filename):
    try:
        parsed = parse_transcript(file)
    except TranscriptFormatError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    transcript = Transcript(
        title=parsed.title or Path(filename).stem,
        filename=filename,
        statement_count=len(parsed.statements),
        statements=[
            Statement(position=i, speaker=s.speaker, role=s.role, text=s.text)
            for i, s in enumerate(parsed.statements)
        ],
    )
    session.add(transcript)
    session.commit()
    request.app.state.worker.submit(transcript.id)
    return transcript


@public_router.get("/health", response_model=Health, tags=["meta"])
def health(request: Request):
    return Health(status="ok", models_loaded=request.app.state.models.loaded)


@router.get("/sample.docx", tags=["meta"])
def download_sample():
    return FileResponse(SAMPLE_PATH, media_type=DOCX_MEDIA_TYPE, filename="sample-transcript.docx")


@router.get("/transcripts", response_model=list[TranscriptSummary], tags=["transcripts"])
def list_transcripts(session: Session = Depends(get_session)):
    return session.scalars(
        select(Transcript).order_by(Transcript.created_at.desc()).limit(HISTORY_LIMIT)
    ).all()


# Plain `def` routes run in FastAPI's thread pool, so parsing a document
# doesn't block other requests.
@router.post(
    "/transcripts",
    response_model=TranscriptSummary,
    status_code=status.HTTP_201_CREATED,
    tags=["transcripts"],
)
def upload_transcript(
    request: Request,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
):
    filename = Path(file.filename or "transcript.docx").name
    if not filename.lower().endswith(".docx"):
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a Word document (.docx)."
        )

    limit = request.app.state.settings.max_upload_bytes
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"The file is larger than {request.app.state.settings.max_upload_mb} MB.",
        )
    return _create_transcript(request, session, io.BytesIO(data), filename)


@router.post(
    "/transcripts/sample",
    response_model=TranscriptSummary,
    status_code=status.HTTP_201_CREATED,
    tags=["transcripts"],
)
def analyze_sample(
    request: Request, response: Response, session: Session = Depends(get_session)
):
    # The sample never changes, so reuse an analysis that's finished or still
    # running. On a slow free-tier CPU a fresh run takes many minutes; this way
    # only the first visitor waits.
    existing = session.scalars(
        select(Transcript)
        .where(
            Transcript.filename == SAMPLE_FILENAME,
            Transcript.status != TranscriptStatus.FAILED,
        )
        .order_by(Transcript.created_at.desc())
        .limit(1)
    ).first()
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return existing
    return _create_transcript(request, session, SAMPLE_PATH, SAMPLE_FILENAME)


@router.get(
    "/transcripts/{transcript_id}", response_model=TranscriptSummary, tags=["transcripts"]
)
def get_transcript(transcript_id: uuid.UUID, session: Session = Depends(get_session)):
    return _get_transcript(session, transcript_id)


@router.get(
    "/transcripts/{transcript_id}/statements",
    response_model=list[StatementOut],
    tags=["transcripts"],
)
def list_statements(transcript_id: uuid.UUID, session: Session = Depends(get_session)):
    return _get_transcript(session, transcript_id).statements


@router.post(
    "/transcripts/{transcript_id}/retry",
    response_model=TranscriptSummary,
    tags=["transcripts"],
)
def retry_analysis(
    transcript_id: uuid.UUID, request: Request, session: Session = Depends(get_session)
):
    transcript = _get_transcript(session, transcript_id)
    if transcript.status != TranscriptStatus.FAILED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only failed analyses can be retried.")
    transcript.status = TranscriptStatus.QUEUED
    transcript.progress = 0.0
    transcript.error = None
    session.commit()
    request.app.state.worker.submit(transcript.id)
    return transcript


@router.delete(
    "/transcripts/{transcript_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["transcripts"],
)
def delete_transcript(transcript_id: uuid.UUID, session: Session = Depends(get_session)):
    session.delete(_get_transcript(session, transcript_id))
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:80] or "transcript"


@router.get("/transcripts/{transcript_id}/export.csv", tags=["transcripts"])
def export_csv(transcript_id: uuid.UUID, session: Session = Depends(get_session)):
    transcript = _get_transcript(session, transcript_id)
    if transcript.status != TranscriptStatus.DONE:
        raise HTTPException(status.HTTP_409_CONFLICT, "This transcript hasn't been analysed yet.")

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    for s in transcript.statements:
        writer.writerow(
            [
                s.speaker,
                s.role,
                s.text,
                s.sentiment,
                s.confidence,
                s.score,
                s.emotion,
                ", ".join(s.focus_areas or []) or "No Strategic Focus Areas",
            ]
        )

    filename = f"{_slugify(transcript.title)}.csv"
    return Response(
        content=buffer.getvalue().encode("utf-8"),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
