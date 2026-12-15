import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.user import TimestampMixin, uuid_pk


class OpportunityStatus(str, enum.Enum):
    NEW = "new"                    # identifiée, pas encore travaillée
    IN_PROGRESS = "in_progress"    # étude / réponse en cours
    SUBMITTED = "submitted"        # offre déposée
    WON = "won"                    # attribuée
    LOST = "lost"                  # perdue
    ABANDONED = "abandoned"        # abandonnée


class Opportunity(Base, TimestampMixin):
    __tablename__ = "opportunities"
    __table_args__ = (
        UniqueConstraint("company_id", "tender_id", name="uq_opportunity_company_tender"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(30), default=OpportunityStatus.NEW.value, index=True, nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    amount: Mapped[int | None] = mapped_column(Integer, nullable=True)  # montant suivi (MAD)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
