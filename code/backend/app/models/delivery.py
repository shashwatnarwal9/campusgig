"""Deliverables and disputes: the evidence a contract is settled from (SRS F8).

Both are evidence, so deliverables are append-only in the database and a
dispute can only move from open to resolved once.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.user import User

if TYPE_CHECKING:
    from app.models.contract import Contract


class Deliverable(Base):
    __tablename__ = "deliverables"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contracts.id", ondelete="RESTRICT"), nullable=False
    )
    uploader_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    # Key in the private object store; never a path or a URL.
    object_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Display name only. Storage never uses it, so it cannot carry a path.
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    uploader: Mapped[User] = relationship(User, lazy="joined")

    __table_args__ = (
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="ck_deliverables_sha256_hex"),
        CheckConstraint("size_bytes > 0", name="ck_deliverables_size_positive"),
        CheckConstraint(
            "char_length(filename) BETWEEN 1 AND 200", name="ck_deliverables_filename_length"
        ),
        Index("ix_deliverables_contract_created", "contract_id", "created_at"),
    )


class DisputeOutcome(enum.StrEnum):
    """The administrator's ruling; each names the terminal contract state it causes."""

    RELEASED = "RELEASED"  # in favour of the worker
    REFUNDED = "REFUNDED"  # in favour of the poster
    SPLIT = "SPLIT"


class Dispute(Base):
    __tablename__ = "disputes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contracts.id", ondelete="RESTRICT"), nullable=False
    )
    # Null when the sweeper opened it because the delivery deadline passed.
    raised_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    outcome: Mapped[DisputeOutcome | None] = mapped_column(
        Enum(DisputeOutcome, name="dispute_outcome"), nullable=True
    )
    worker_share_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    contract: Mapped[Contract] = relationship(back_populates="dispute", lazy="joined")
    raised_by: Mapped[User | None] = relationship(User, foreign_keys=[raised_by_id], lazy="joined")
    resolved_by: Mapped[User | None] = relationship(
        User, foreign_keys=[resolved_by_id], lazy="joined"
    )

    __table_args__ = (
        # One dispute per contract: a contract enters DISPUTED at most once.
        UniqueConstraint("contract_id", name="uq_disputes_contract_id"),
        CheckConstraint("char_length(reason) BETWEEN 10 AND 2000", name="ck_disputes_reason"),
        CheckConstraint(
            "(outcome IS NULL) = (resolved_at IS NULL) "
            "AND (outcome IS NULL) = (resolved_by_id IS NULL)",
            name="ck_disputes_resolution_complete",
        ),
        CheckConstraint(
            "(outcome = 'SPLIT') = (worker_share_paise IS NOT NULL)",
            name="ck_disputes_split_share",
        ),
        CheckConstraint(
            "worker_share_paise IS NULL OR worker_share_paise > 0",
            name="ck_disputes_share_positive",
        ),
        Index("ix_disputes_open_created", "created_at", postgresql_where=text("outcome IS NULL")),
    )
