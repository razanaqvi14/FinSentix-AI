import csv
import io

from app.models import Transcript, TranscriptStatus
from tests.conftest import SMALL_TRANSCRIPT, docx_file, make_client, wait_for_analysis

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def upload(client, file, name="call.docx"):
    return client.post("/api/transcripts", files={"file": (name, file, DOCX)})


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok", "models_loaded": False}


def test_sample_download(client):
    response = client.get("/api/sample.docx")
    assert response.status_code == 200
    assert response.content[:2] == b"PK"  # docx is a zip


def test_sample_analysis_end_to_end(client):
    created = client.post("/api/transcripts/sample")
    assert created.status_code == 201
    body = created.json()
    assert body["status"] in ("queued", "processing", "done")
    assert body["statement_count"] == 336

    done = wait_for_analysis(client, body["id"])
    assert done["status"] == "done"
    assert done["progress"] == 1.0
    assert done["positive_count"] + done["negative_count"] + done["neutral_count"] == 336
    assert done["net_sentiment"] is not None

    statements = client.get(f"/api/transcripts/{body['id']}/statements").json()
    assert [s["position"] for s in statements] == list(range(336))
    assert all(s["sentiment"] in ("Positive", "Negative", "Neutral") for s in statements)

    history = client.get("/api/transcripts").json()
    assert [t["id"] for t in history] == [body["id"]]

    # Asking again reuses the finished analysis instead of starting over.
    again = client.post("/api/transcripts/sample")
    assert again.status_code == 200
    assert again.json()["id"] == body["id"]
    assert len(client.get("/api/transcripts").json()) == 1


def test_upload_and_csv_export(client):
    created = upload(client, docx_file(SMALL_TRANSCRIPT))
    assert created.status_code == 201
    transcript_id = created.json()["id"]
    assert created.json()["title"] == "Example Corp Q3 2026 Earnings Call"
    wait_for_analysis(client, transcript_id)

    response = client.get(f"/api/transcripts/{transcript_id}/export.csv")
    assert response.status_code == 200
    assert 'filename="example-corp-q3-2026-earnings-call.csv"' in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert list(rows[0].keys()) == [
        "Speaker",
        "Role",
        "Statement",
        "Sentiment Label",
        "Confidence Rate",
        "Sentiment Score",
        "Emotion",
        "Strategic Focus Areas",
    ]
    assert rows[0]["Speaker"] == "Jane Doe"
    assert rows[0]["Sentiment Label"] == "Positive"
    assert rows[1]["Strategic Focus Areas"] == "No Strategic Focus Areas"


def test_export_before_analysis_finishes_is_rejected(tmp_path):
    with make_client(tmp_path, analyzer=lambda texts, progress: (_ for _ in ()).throw(RuntimeError)) as client:
        transcript_id = upload(client, docx_file(SMALL_TRANSCRIPT)).json()["id"]
        wait_for_analysis(client, transcript_id)
        assert client.get(f"/api/transcripts/{transcript_id}/export.csv").status_code == 409


def test_rejects_non_docx(client):
    response = upload(client, io.BytesIO(b"hello"), name="notes.txt")
    assert response.status_code == 415


def test_rejects_malformed_docx_with_message(client):
    response = upload(client, docx_file(["Just a memo", "Nothing to see."]))
    assert response.status_code == 422
    assert "Company Participants" in response.json()["detail"]
    assert client.get("/api/transcripts").json() == []


def test_rejects_oversized_upload(tmp_path):
    with make_client(tmp_path, max_upload_mb=1) as client:
        response = upload(client, io.BytesIO(b"0" * (1024 * 1024 + 1)))
        assert response.status_code == 413


def test_unknown_transcript_is_404(client):
    assert client.get("/api/transcripts/00000000-0000-0000-0000-000000000000").status_code == 404


def test_delete_removes_transcript_and_statements(client):
    transcript_id = upload(client, docx_file(SMALL_TRANSCRIPT)).json()["id"]
    wait_for_analysis(client, transcript_id)

    assert client.delete(f"/api/transcripts/{transcript_id}").status_code == 204
    assert client.get(f"/api/transcripts/{transcript_id}").status_code == 404
    assert client.get(f"/api/transcripts/{transcript_id}/statements").status_code == 404
    with client.app.state.session_factory() as session:
        remaining = session.execute(Transcript.__table__.select()).all()
        statements = session.execute(
            Transcript.metadata.tables["statements"].select()
        ).all()
    assert remaining == [] and statements == []


def test_failed_analysis_can_be_retried(tmp_path):
    calls = {"count": 0}

    def flaky(texts, progress):
        from tests.conftest import fake_analyzer

        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("model crashed")
        return fake_analyzer(texts, progress)

    with make_client(tmp_path, analyzer=flaky) as client:
        transcript_id = upload(client, docx_file(SMALL_TRANSCRIPT)).json()["id"]
        failed = wait_for_analysis(client, transcript_id)
        assert failed["status"] == "failed"
        assert failed["error"].startswith("Analysis failed")

        retried = client.post(f"/api/transcripts/{transcript_id}/retry")
        assert retried.status_code == 200
        assert wait_for_analysis(client, transcript_id)["status"] == "done"
        assert client.post(f"/api/transcripts/{transcript_id}/retry").status_code == 409


def test_unfinished_analyses_resume_after_restart(tmp_path):
    with make_client(tmp_path) as client:
        transcript_id = upload(client, docx_file(SMALL_TRANSCRIPT)).json()["id"]
        wait_for_analysis(client, transcript_id)
        # Simulate a crash mid-analysis.
        with client.app.state.session_factory() as session:
            transcript = session.get(Transcript, __import__("uuid").UUID(transcript_id))
            transcript.status = TranscriptStatus.PROCESSING
            transcript.progress = 0.4
            session.commit()

    with make_client(tmp_path) as client:
        assert wait_for_analysis(client, transcript_id)["status"] == "done"


def test_api_key_is_enforced_when_configured(tmp_path):
    with make_client(tmp_path, api_key="s3cret") as client:
        assert client.get("/api/transcripts").status_code == 401
        assert client.get("/api/transcripts", headers={"X-API-Key": "wrong"}).status_code == 401
        assert client.get("/api/transcripts", headers={"X-API-Key": "s3cret"}).status_code == 200
        # Health stays open for platform checks.
        assert client.get("/api/health").status_code == 200


def test_postgres_urls_are_rewritten_for_psycopg():
    from app.config import Settings

    url = Settings(database_url="postgres://u:p@host:5432/db").database_url
    assert url == "postgresql+psycopg://u:p@host:5432/db"
