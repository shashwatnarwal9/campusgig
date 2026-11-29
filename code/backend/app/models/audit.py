"""The audit log of administrative and money-moving actions (SRS NFR-20, FR-2.8).

Written in the same transaction as the action it records, and append-only in
the database (migration 0009), so it cannot be edited by anyone through the
application, administrators included.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.user import User


class AuditAction(enum.StrEnum):
    # Money: one per ledger transaction, named after its reason.
    LEDGER_DEPOSIT = "LEDGER_DEPOSIT"
    LEDGER_ESCROW_HOLD = "LEDGER_ESCROW_HOLD"
    LEDGER_ESCROW_RELEASE = "LEDGER_ESCROW_RELEASE"
    LEDGER_ESCROW_REFUND = "LEDGER_ESCROW_REFUND"
    LEDGER_ESCROW_SPLIT = "LEDGER_ESCROW_SPLIT"
    # Administration
    DISPUTE_RESOLVED = "DISPUTE_RESOLVED"
    GIG_TAKEN_DOWN = "GIG_TAKEN_DOWN"
    ROLE_CHANGED = "ROLE_CHANGED"
    RECONCILIATION_RUN = "RECONCILIATION_RUN"


class AuditEntry(Base):
    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    target_type: Mapped[str] = mapped_column(Text, nullable=False)
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    actor: Mapped[User | None] = relationship(User, lazy="joined")

    __table_args__ = (
        CheckConstraint("action ~ '^[A-Z][A-Z_]{2,63}$'", name="ck_audit_log_action"),
        CheckConstraint("target_type ~ '^[a-z][a-z_]{2,63}$'", name="ck_audit_log_target_type"),
        Index("ix_audit_log_created", text("created_at DESC")),
        Index("ix_audit_log_action_created", "action", "created_at"),
        Index("ix_audit_log_target", "target_type", "target_id"),
    )
