import enum
import uuid

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.gig import Gig
from app.models.user import User


class ApplicationStatus(enum.StrEnum):
    APPLIED = "APPLIED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    COMPLETED = "COMPLETED"
    # The applicant pulled out before being accepted (FR-4.8).
    WITHDRAWN = "WITHDRAWN"


class Application(Base, TimestampMixin):
    """A student's application to work a gig, optionally at a priced bid (FR-4.9).

    `bid_paise` is the applicant's price; null means the posted budget. The
    poster may answer with `counter_paise`; the applicant accepting it turns it
    into their bid. Awarding always uses the applicant's current price, so a
    counter-offer only binds once the applicant agrees to it.
    """

    __tablename__ = "applications"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    gig_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("gigs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    applicant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[ApplicationStatus] = mapped_column(
        Enum(ApplicationStatus, name="application_status"),
        nullable=False,
        server_default=ApplicationStatus.APPLIED.value,
    )
    bid_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    counter_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    gig: Mapped[Gig] = relationship(Gig, lazy="joined")
    applicant: Mapped[User] = relationship(User, lazy="joined")

    @property
    def offer_paise(self) -> int:
        """The price this application would be awarded at right now."""
        if self.bid_paise is not None:
            return self.bid_paise
        return int(self.gig.budget * 100)

    __table_args__ = (
        CheckConstraint("bid_paise IS NULL OR bid_paise > 0", name="ck_applications_bid_positive"),
        CheckConstraint(
            "counter_paise IS NULL OR counter_paise > 0", name="ck_applications_counter_positive"
        ),
        # One application per person per gig, enforced by the database rather
        # than by a check-then-insert race.
        UniqueConstraint("gig_id", "applicant_id", name="uq_applications_gig_applicant"),
        UniqueConstraint("id", "gig_id", "applicant_id", name="uq_applications_contract_ref"),
        Index("ix_applications_applicant_status", "applicant_id", "status"),
    )
