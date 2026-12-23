"""Manage the settlement inputs owned by payments."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement

from app.core.auth.models import ClinicMembership, User

from .models import PatientEarnedEntry
from .payout_models import ProductionLabEntry, ProductionPayoutHistory, ProfessionalPayoutRate


class PayoutNotFoundError(LookupError):
    pass


class DuplicatePayoutRateError(ValueError):
    pass


def _lab_state(entry: ProductionLabEntry) -> dict:
    return {
        "amount": str(entry.amount),
        "note": entry.note,
        "deleted": entry.deleted_at is not None,
    }


def _audit(
    db: AsyncSession,
    target: ProfessionalPayoutRate | ProductionLabEntry,
    action: str,
    actor_id: UUID,
    now: datetime,
    before: dict | None,
) -> None:
    is_rate = isinstance(target, ProfessionalPayoutRate)
    db.add(
        ProductionPayoutHistory(
            clinic_id=target.clinic_id,
            target_type="rate" if is_rate else "lab_entry",
            target_id=target.id,
            action=action,
            changed_by=actor_id,
            changed_at=now,
            previous_state=before,
            new_state={"percent": str(target.percent)} if is_rate else _lab_state(target),
        )
    )


class ProductionPayoutService:
    @staticmethod
    async def professionals(
        db: AsyncSession, clinic_id: UUID
    ) -> list[tuple[UUID, str, bool, list[ProfessionalPayoutRate]]]:
        member = ClinicMembership
        rate = ProfessionalPayoutRate
        eligible = select(member.user_id).where(
            member.clinic_id == clinic_id, member.is_professional.is_(True)
        )
        query = (
            select(User, User.id.in_(eligible).label("eligible"), rate)
            .outerjoin(rate, and_(rate.professional_id == User.id, rate.clinic_id == clinic_id))
            .where(or_(User.id.in_(eligible), rate.id.is_not(None)))
            .order_by(User.last_name, User.first_name, User.id, rate.effective_from.desc())
        )
        groups: dict[UUID, tuple[UUID, str, bool, list[ProfessionalPayoutRate]]] = {}
        for user, can_add, row in await db.execute(query):
            if user.id not in groups:
                groups[user.id] = (
                    user.id,
                    f"{user.first_name} {user.last_name}".strip(),
                    can_add,
                    [],
                )
            if row is not None:
                groups[user.id][3].append(row)
        return list(groups.values())

    @staticmethod
    async def create_rate(
        db: AsyncSession,
        clinic_id: UUID,
        actor_id: UUID,
        professional_id: UUID,
        effective_from: date,
        percent: Decimal,
    ) -> ProfessionalPayoutRate:
        membership = await db.scalar(
            select(ClinicMembership.id)
            .where(
                ClinicMembership.clinic_id == clinic_id,
                ClinicMembership.user_id == professional_id,
                ClinicMembership.is_professional.is_(True),
            )
            .with_for_update()
        )
        if membership is None:
            raise PayoutNotFoundError("Professional not found")
        now = datetime.now(UTC)
        rate = await db.scalar(
            insert(ProfessionalPayoutRate)
            .values(
                clinic_id=clinic_id,
                professional_id=professional_id,
                effective_from=effective_from,
                percent=percent,
                created_at=now,
                created_by=actor_id,
            )
            .on_conflict_do_nothing(constraint="uq_payout_rate_clinic_professional_date")
            .returning(ProfessionalPayoutRate)
        )
        if rate is None:
            raise DuplicatePayoutRateError("A rate already exists for that effective date")
        _audit(db, rate, "created", actor_id, now, None)
        await db.flush()
        return rate

    @staticmethod
    async def correct_rate(
        db: AsyncSession,
        clinic_id: UUID,
        actor_id: UUID,
        rate_id: UUID,
        percent: Decimal,
    ) -> ProfessionalPayoutRate:
        rate = await db.scalar(
            select(ProfessionalPayoutRate)
            .where(
                ProfessionalPayoutRate.clinic_id == clinic_id, ProfessionalPayoutRate.id == rate_id
            )
            .with_for_update()
        )
        if rate is None:
            raise PayoutNotFoundError("Rate not found")
        if rate.percent != percent:
            now = datetime.now(UTC)
            before = {"percent": str(rate.percent)}
            rate.percent = percent
            rate.updated_at = now
            rate.updated_by = actor_id
            _audit(db, rate, "corrected", actor_id, now, before)
            await db.flush()
        return rate

    @staticmethod
    async def _work(
        db: AsyncSession, clinic_id: UUID, work_id: UUID, *, lock: bool = False
    ) -> PatientEarnedEntry:
        query = select(PatientEarnedEntry).where(
            PatientEarnedEntry.clinic_id == clinic_id, PatientEarnedEntry.id == work_id
        )
        work = await db.scalar(query.with_for_update() if lock else query)
        if work is None:
            raise PayoutNotFoundError("Production work not found")
        return work

    @staticmethod
    def _active_lab(clinic_id: UUID, work: PatientEarnedEntry) -> ColumnElement[bool]:
        lab = ProductionLabEntry
        return and_(
            lab.clinic_id == clinic_id,
            lab.treatment_id == work.treatment_id,
            lab.source_session_id.is_not_distinct_from(work.source_session_id),
            lab.deleted_at.is_(None),
        )

    @classmethod
    async def lab_entries(
        cls,
        db: AsyncSession,
        clinic_id: UUID,
        work_id: UUID,
    ) -> tuple[list[ProductionLabEntry], Decimal]:
        work = await cls._work(db, clinic_id, work_id)
        lab = ProductionLabEntry
        rows = await db.execute(
            select(lab, func.sum(lab.amount).over().label("total"))
            .where(cls._active_lab(clinic_id, work))
            .order_by(lab.created_at, lab.id)
        )
        entries = rows.all()
        return [row[0] for row in entries], entries[0].total if entries else Decimal("0.00")

    @classmethod
    async def create_lab_entry(
        cls,
        db: AsyncSession,
        clinic_id: UUID,
        actor_id: UUID,
        work_id: UUID,
        amount: Decimal,
        note: str | None,
    ) -> ProductionLabEntry:
        work = await cls._work(db, clinic_id, work_id, lock=True)
        now = datetime.now(UTC)
        entry = ProductionLabEntry(
            clinic_id=clinic_id,
            treatment_id=work.treatment_id,
            source_session_id=work.source_session_id,
            amount=amount,
            note=note,
            created_by=actor_id,
            created_at=now,
        )
        db.add(entry)
        await db.flush()
        _audit(db, entry, "created", actor_id, now, None)
        await db.flush()
        return entry

    @classmethod
    async def _lab_entry(
        cls, db: AsyncSession, clinic_id: UUID, work_id: UUID, entry_id: UUID
    ) -> ProductionLabEntry:
        work = await cls._work(db, clinic_id, work_id, lock=True)
        entry = await db.scalar(
            select(ProductionLabEntry)
            .where(cls._active_lab(clinic_id, work), ProductionLabEntry.id == entry_id)
            .with_for_update()
        )
        if entry is None:
            raise PayoutNotFoundError("Laboratory entry not found")
        return entry

    @classmethod
    async def update_lab_entry(
        cls,
        db: AsyncSession,
        clinic_id: UUID,
        actor_id: UUID,
        work_id: UUID,
        entry_id: UUID,
        amount: Decimal,
        note: str | None,
    ) -> ProductionLabEntry:
        entry = await cls._lab_entry(db, clinic_id, work_id, entry_id)
        if entry.amount != amount or entry.note != note:
            now = datetime.now(UTC)
            before = _lab_state(entry)
            entry.amount = amount
            entry.note = note
            entry.updated_at = now
            entry.updated_by = actor_id
            _audit(db, entry, "updated", actor_id, now, before)
            await db.flush()
        return entry

    @classmethod
    async def delete_lab_entry(
        cls,
        db: AsyncSession,
        clinic_id: UUID,
        actor_id: UUID,
        work_id: UUID,
        entry_id: UUID,
    ) -> None:
        entry = await cls._lab_entry(db, clinic_id, work_id, entry_id)
        now = datetime.now(UTC)
        before = _lab_state(entry)
        entry.deleted_at = now
        entry.deleted_by = actor_id
        _audit(db, entry, "deleted", actor_id, now, before)
        await db.flush()
