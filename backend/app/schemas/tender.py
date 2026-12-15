import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class TenderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reference: str | None
    object: str
    buyer_name: str | None
    procedure_type: str | None
    nature: str | None
    execution_location: str | None
    region: str | None
    city: str | None
    publication_date: date | None
    deadline: datetime | None
    estimated_amount: int | None
    provisional_guarantee: int | None
    final_guarantee_pct: float | None
    retention_pct: float | None
    execution_duration_days: int | None
    status: str
    source_url: str | None
    documents_meta: list
    is_demo: bool
    first_seen_at: datetime
    is_favorite: bool = False


class TenderListResponse(BaseModel):
    items: list[TenderOut]
    total: int
    page: int
    page_size: int
    pages: int


class TenderSearchParams(BaseModel):
    q: str | None = None
    reference: str | None = None
    buyer: str | None = None
    region: str | None = None
    city: str | None = None
    nature: str | None = None
    procedure_type: str | None = None
    status: str | None = None
    published_from: str | None = None
    published_to: str | None = None
    deadline_from: str | None = None
    deadline_to: str | None = None
    amount_min: int | None = None
    amount_max: int | None = None
    exclude_keywords: str | None = None
    favorites_only: bool = False
    include_demo: bool = True
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    sort: str = "deadline_asc"


class ImportResult(BaseModel):
    created: int
    duplicates: int
    updated: int
    errors: int


class SavedSearchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    filters: dict
    is_alert_enabled: bool = False


class SavedSearchUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    filters: dict | None = None
    is_alert_enabled: bool | None = None


class SavedSearchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    filters: dict
    is_alert_enabled: bool
    created_at: datetime


class TenderSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    source_type: str
    is_active: bool
    last_sync_at: datetime | None
    last_sync_status: str | None
    tenders_imported: int


class TenderDetail(TenderOut):
    history: list[dict] = []
