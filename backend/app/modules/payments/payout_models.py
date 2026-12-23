"""Payment-owned tables for professional production settlements."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ProfessionalPayoutRate(Base):
    __tablename__ = "professional_payout_rates"
    __table_args__ = (
        UniqueConstraint(
            "clinic_id",
            "professional_id",
            "effective_from",
            name="uq_payout_rate_clinic_professional_date",
        ),
        CheckConstraint("percent BETWEEN 0 AND 100", name="ck_professional_payout_rate_percent"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    clinic_id: Mapped[UUID] = mapped_column(ForeignKey("clinics.id"), index=True)
    professional_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    effective_from: Mapped[date] = mapped_column(Date)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProductionLabEntry(Base):
    __tablename__ = "production_lab_entries"
    __table_args__ = (
        Index("ix_production_lab_work", "clinic_id", "treatment_id", "source_session_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    clinic_id: Mapped[UUID] = mapped_column(ForeignKey("clinics.id"), index=True)
    treatment_id: Mapped[UUID]
    source_session_id: Mapped[UUID | None]
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    note: Mapped[str | None] = mapped_column(String(160))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProductionPayoutHistory(Base):
    """Append-only changes to payout inputs, independent of patient payments."""

    __tablename__ = "production_payout_history"
    __table_args__ = (
        Index("ix_production_payout_history_target", "clinic_id", "target_id", "changed_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    clinic_id: Mapped[UUID] = mapped_column(ForeignKey("clinics.id"), index=True)
    target_type: Mapped[str] = mapped_column(String(16))
    target_id: Mapped[UUID]
    action: Mapped[str] = mapped_column(String(16))
    changed_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    previous_state: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    new_state: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
