"""Ratings between the two parties of a settled contract (SRS FR-8.6).

A rating is evidence for the derived reputation summary (FR-8.7), so the
database makes it append-only and checks, on insert, that the contract is
settled and that rater and ratee are its poster and worker (migration 0008).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.user import User


class Rating(Base):
    __tablename__ = "ratings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contracts.id", ondelete="RESTRICT"), nullable=False
    )
    rater_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    ratee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    rater: Mapped[User] = relationship(User, foreign_keys=[rater_id], lazy="joined")
    ratee: Mapped[User] = relationship(User, foreign_keys=[ratee_id], lazy="joined")

    __table_args__ = (
        UniqueConstraint("contract_id", "rater_id", name="uq_ratings_contract_rater"),
        CheckConstraint("score BETWEEN 1 AND 5", name="ck_ratings_score_range"),
        CheckConstraint("rater_id <> ratee_id", name="ck_ratings_not_self"),
        CheckConstraint(
            "comment IS NULL OR char_length(comment) BETWEEN 1 AND 1000",
            name="ck_ratings_comment_length",
        ),
        Index("ix_ratings_ratee_created", "ratee_id", "created_at"),
    )
