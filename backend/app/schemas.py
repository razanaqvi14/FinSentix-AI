import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

Status = Literal["queued", "processing", "done", "failed"]


class TranscriptSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    filename: str
    created_at: datetime
    status: Status
    progress: float
    stage: str | None
    error: str | None
    analyzed_at: datetime | None
    statement_count: int
    positive_count: int
    negative_count: int
    neutral_count: int
    net_sentiment: float | None


class StatementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    speaker: str
    role: str
    text: str
    sentiment: Literal["Positive", "Negative", "Neutral"] | None
    confidence: float | None
    score: float | None
    emotion: str | None
    focus_areas: list[str] | None


class Health(BaseModel):
    status: Literal["ok"]
    models_loaded: bool
