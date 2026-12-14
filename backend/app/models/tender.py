import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.user import TimestampMixin, uuid_pk


class TenderStatus(str, enum.Enum):
    OPEN = "open"                # candidature possible
    CLOSED = "closed"            # date limite dépassée
    AWARDED = "awarded"          # attribué
    CANCELLED = "cancelled"      # annulé
    UNKNOWN = "unknown"


class ProcedureType(str, enum.Enum):
    AOO = "appel_d_offres_ouvert"
    AOR = "appel_d_offres_rest_reint"
    CONCOURS = "concours"
    NEGOCIE = "marche_negocie"
    ENTENTE_DIRECTE = "entente_directe"
    CONSULTATION = "consultation"
    AUTRE = "autre"


class TenderSource(Base, TimestampMixin):
    __tablename__ = "tender_sources"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), default="manual_import", nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    config: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    tenders_imported: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Tender(Base, TimestampMixin):
    __tablename__ = "tenders"

    id: Mapped[uuid.UUID] = uuid_pk()
    reference: Mapped[str | None] = mapped_column(String(200), index=True, nullable=True)
    object: Mapped[str] = mapped_column(Text, nullable=False)
    buyer_name: Mapped[str | None] = mapped_column(String(300), index=True, nullable=True)
    procedure_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    nature: Mapped[str | None] = mapped_column(String(120), nullable=True)  # travaux/fournitures/services
    execution_location: Mapped[str | None] = mapped_column(String(300), nullable=True)
    region: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    publication_date: Mapped[date | None] = mapped_column(Date, index=True, nullable=True)
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    estimated_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)  # MAD
    provisional_guarantee: Mapped[int | None] = mapped_column(Integer, nullable=True)
    final_guarantee_pct: Mapped[float | None] = mapped_column(nullable=True)
    retention_pct: Mapped[float | None] = mapped_column(nullable=True)
    execution_duration_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default=TenderStatus.UNKNOWN.value, index=True, nullable=False
    )
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tender_sources.id", ondelete="SET NULL"), nullable=True
    )
    documents_meta: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    dedupe_key: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    is_demo: Mapped[bool] = mapped_column(default=False, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TenderDocument(Base):
    __tablename__ = "tender_documents"

    id: Mapped[uuid.UUID] = uuid_pk()
    tender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    doc_type: Mapped[str] = mapped_column(String(60), nullable=False)  # CPS, BPU, DQE, RC...
    title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    storage_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class TenderHistory(Base):
    __tablename__ = "tender_history"

    id: Mapped[uuid.UUID] = uuid_pk()
    tender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    changes: Mapped[dict] = mapped_column(JSONB, nullable=False)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    source: Mapped[str] = mapped_column(String(50), default="import", nullable=False)


class TenderFavorite(Base):
    __tablename__ = "tender_favorites"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SavedSearch(Base, TimestampMixin):
    __tablename__ = "saved_searches"

    id: Mapped[uuid.UUID] = uuid_pk()
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    filters: Mapped[dict] = mapped_column(JSONB, nullable=False)
    is_alert_enabled: Mapped[bool] = mapped_column(default=False, nullable=False)


class SearchHistory(Base):
    __tablename__ = "search_history"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    query: Mapped[dict] = mapped_column(JSONB, nullable=False)
    results_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
