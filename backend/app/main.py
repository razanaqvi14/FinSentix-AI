import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.transcripts import public_router
from app.api.transcripts import router as transcripts_router
from app.config import Settings, get_settings
from app.db import Base, make_engine, make_session_factory
from app.nlp.cleaning import ensure_nltk_data
from app.nlp.inference import ModelRegistry, analyze_statements
from app.services.analysis import AnalysisWorker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def _preload(registry):
    try:
        registry.get()
        logger.info("Models loaded")
    except Exception:
        # Not fatal: the first analysis will try again and report the failure.
        logger.exception("Preloading models failed")


def create_app(settings: Settings | None = None, analyzer=None, models: ModelRegistry | None = None):
    """Build the app. Tests pass their own settings and a fake analyzer."""
    settings = settings or get_settings()
    engine = make_engine(settings.database_url)
    session_factory = make_session_factory(engine)
    models = models or ModelRegistry()
    analyzer = analyzer or (lambda texts, progress: analyze_statements(texts, models.get(), progress))
    worker = AnalysisWorker(session_factory, analyzer)

    @asynccontextmanager
    async def lifespan(_app):
        Base.metadata.create_all(engine)
        ensure_nltk_data()
        if settings.preload_models:
            threading.Thread(target=_preload, args=(models,), daemon=True).start()
        resumed = worker.resume_unfinished()
        if resumed:
            logger.info("Requeued %d unfinished analyses", resumed)
        yield
        worker.shutdown()
        engine.dispose()

    app = FastAPI(title="FinSentix AI API", version="2.0.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.models = models
    app.state.worker = worker

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(public_router)
    app.include_router(transcripts_router)
    return app


app = create_app()
