"""Runs analyses one at a time on a background thread.

One worker thread is enough: the models already use every CPU core, and
running two transcripts at once would only double memory use.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from statistics import fmean

from sqlalchemy import select, update

from app.models import Statement, Transcript, TranscriptStatus

logger = logging.getLogger(__name__)

# Write progress to the database at most this often (fraction of the bar).
PROGRESS_STEP = 0.02
FAILURE_MESSAGE = "Analysis failed. Try again, and if it keeps failing check the server logs."


class AnalysisWorker:
    def __init__(self, session_factory, analyzer):
        """analyzer(texts, progress) -> list[StatementAnalysis]"""
        self._session_factory = session_factory
        self._analyzer = analyzer
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="analysis")

    def submit(self, transcript_id):
        return self._executor.submit(self._run, transcript_id)

    def resume_unfinished(self):
        """Requeue transcripts that were waiting or mid-analysis at shutdown."""
        with self._session_factory() as session:
            ids = session.scalars(
                select(Transcript.id)
                .where(Transcript.status.in_(TranscriptStatus.UNFINISHED))
                .order_by(Transcript.created_at)
            ).all()
            if ids:
                session.execute(
                    update(Transcript)
                    .where(Transcript.id.in_(ids))
                    .values(status=TranscriptStatus.QUEUED, progress=0.0, stage=None)
                )
                session.commit()
        for transcript_id in ids:
            self.submit(transcript_id)
        return len(ids)

    def shutdown(self):
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _set(self, transcript_id, **values):
        with self._session_factory() as session:
            session.execute(update(Transcript).where(Transcript.id == transcript_id).values(**values))
            session.commit()

    def _run(self, transcript_id):
        try:
            with self._session_factory() as session:
                texts = session.scalars(
                    select(Statement.text)
                    .where(Statement.transcript_id == transcript_id)
                    .order_by(Statement.position)
                ).all()
            if not texts:
                return  # deleted before we got to it

            self._set(
                transcript_id,
                status=TranscriptStatus.PROCESSING,
                progress=0.0,
                stage="Loading models",
                error=None,
            )

            last = {"progress": -1.0, "stage": None}

            def progress(fraction, stage):
                if stage != last["stage"] or fraction - last["progress"] >= PROGRESS_STEP:
                    last.update(progress=fraction, stage=stage)
                    self._set(transcript_id, progress=round(fraction, 3), stage=stage)

            results = self._analyzer(list(texts), progress)
            self._save_results(transcript_id, results)
        except Exception:
            logger.exception("Analysis of transcript %s failed", transcript_id)
            self._set(
                transcript_id,
                status=TranscriptStatus.FAILED,
                stage=None,
                error=FAILURE_MESSAGE,
            )

    def _save_results(self, transcript_id, results):
        with self._session_factory() as session:
            transcript = session.get(Transcript, transcript_id)
            if transcript is None:
                return  # deleted while analysing

            for statement, result in zip(transcript.statements, results, strict=True):
                statement.sentiment = result.sentiment
                statement.confidence = result.confidence
                statement.score = result.score
                statement.emotion = result.emotion
                statement.focus_areas = result.focus_areas

            labels = [result.sentiment for result in results]
            transcript.positive_count = labels.count("Positive")
            transcript.negative_count = labels.count("Negative")
            transcript.neutral_count = labels.count("Neutral")
            transcript.net_sentiment = fmean(result.score for result in results)
            transcript.status = TranscriptStatus.DONE
            transcript.progress = 1.0
            transcript.stage = None
            transcript.analyzed_at = datetime.now(UTC)
            session.commit()
