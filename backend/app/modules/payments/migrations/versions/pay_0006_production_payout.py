"""Professional payout rates, laboratory entries and their history."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "pay_0006"
down_revision = "pay_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "professional_payout_rates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("clinic_id", sa.Uuid(), sa.ForeignKey("clinics.id"), nullable=False),
        sa.Column("professional_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint(
            "clinic_id",
            "professional_id",
            "effective_from",
            name="uq_payout_rate_clinic_professional_date",
        ),
        sa.CheckConstraint("percent BETWEEN 0 AND 100", name="ck_professional_payout_rate_percent"),
    )
    op.create_index(
        "ix_professional_payout_rates_clinic_id", "professional_payout_rates", ["clinic_id"]
    )

    op.create_table(
        "production_lab_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("clinic_id", sa.Uuid(), sa.ForeignKey("clinics.id"), nullable=False),
        sa.Column("treatment_id", sa.Uuid(), nullable=False),
        sa.Column("source_session_id", sa.Uuid()),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("note", sa.String(160)),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.Column("deleted_by", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_production_lab_entries_clinic_id", "production_lab_entries", ["clinic_id"])
    op.create_index(
        "ix_production_lab_work",
        "production_lab_entries",
        ["clinic_id", "treatment_id", "source_session_id"],
    )

    op.create_table(
        "production_payout_history",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("clinic_id", sa.Uuid(), sa.ForeignKey("clinics.id"), nullable=False),
        sa.Column("target_type", sa.String(16), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("changed_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("previous_state", JSONB()),
        sa.Column("new_state", JSONB()),
    )
    op.create_index(
        "ix_production_payout_history_clinic_id", "production_payout_history", ["clinic_id"]
    )
    op.create_index(
        "ix_production_payout_history_target",
        "production_payout_history",
        ["clinic_id", "target_id", "changed_at"],
    )


def downgrade() -> None:
    op.drop_table("production_payout_history")
    op.drop_table("production_lab_entries")
    op.drop_table("professional_payout_rates")
