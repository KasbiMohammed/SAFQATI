import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.tender import TenderOut


class OpportunityCreate(BaseModel):
    tender_id: uuid.UUID
    notes: str | None = Field(default=None, max_length=5000)
    amount: int | None = Field(default=None, ge=0)


class OpportunityUpdate(BaseModel):
    status: str | None = None
    notes: str | None = Field(default=None, max_length=5000)
    amount: int | None = Field(default=None, ge=0)


class OpportunityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tender_id: uuid.UUID
    status: str
    notes: str | None
    amount: int | None
    created_by_id: uuid.UUID
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class OpportunityDetail(OpportunityOut):
    tender: TenderOut


class OpportunityListResponse(BaseModel):
    items: list[OpportunityDetail]
    total: int
    page: int
    page_size: int
    pages: int
