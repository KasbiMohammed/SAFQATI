import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SemanticSearchRequest(BaseModel):
    q: str = Field(min_length=2, max_length=500)
    limit: int = Field(default=20, ge=1, le=100)
    min_score: float = Field(default=0.0, ge=0.0, le=1.0)


class SemanticHitOut(BaseModel):
    tender_id: uuid.UUID
    score: float
    reference: str | None
    object: str
    buyer_name: str | None
    region: str | None
    deadline: datetime | None


class MatchCriterionOut(BaseModel):
    name: str
    score: float
    weight: float
    detail: str
    status: str


class MatchResultOut(BaseModel):
    tender_id: uuid.UUID
    global_score: float
    criteria: list[MatchCriterionOut]
    missing_info: list[str]
    disclaimer: str


class MatchedTenderOut(BaseModel):
    tender: dict
    match: MatchResultOut


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tender_id: uuid.UUID | None
    original_filename: str
    status: str
    provider: str | None
    ocr_used: bool
    language_detected: str | None
    error: str | None
    created_at: datetime


class AnalysisDetail(AnalysisOut):
    result: dict | None
    requirements: list[dict] = Field(default_factory=list)
    file_size: int
