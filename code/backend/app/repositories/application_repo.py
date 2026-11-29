import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.application import Application, ApplicationStatus


def create(
    db: Session,
    *,
    gig_id: uuid.UUID,
    applicant_id: uuid.UUID,
    message: str | None,
    bid_paise: int | None = None,
) -> Application:
    application = Application(
        gig_id=gig_id, applicant_id=applicant_id, message=message, bid_paise=bid_paise
    )
    db.add(application)
    db.flush()
    return application


def get(db: Session, application_id: uuid.UUID) -> Application | None:
    return db.get(Application, application_id)


def get_for_gig_and_applicant(
    db: Session, gig_id: uuid.UUID, applicant_id: uuid.UUID
) -> Application | None:
    return db.scalar(
        select(Application).where(
            Application.gig_id == gig_id, Application.applicant_id == applicant_id
        )
    )


def list_for_applicant(
    db: Session,
    applicant_id: uuid.UUID,
    *,
    status: ApplicationStatus | None = None,
    page: int = 1,
    page_size: int = 12,
) -> tuple[list[Application], int]:
    conditions = [Application.applicant_id == applicant_id]
    if status is not None:
        conditions.append(Application.status == status)
    total = db.scalar(select(func.count()).select_from(Application).where(*conditions)) or 0
    rows = (
        db.scalars(
            select(Application)
            .where(*conditions)
            .order_by(Application.created_at.desc(), Application.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return list(rows), total


def list_for_gig(db: Session, gig_id: uuid.UUID) -> list[Application]:
    return list(
        db.scalars(
            select(Application)
            .where(Application.gig_id == gig_id)
            .order_by(Application.created_at.asc())
        )
        .unique()
        .all()
    )


def count_by_status(db: Session, applicant_id: uuid.UUID) -> dict[str, int]:
    rows = db.execute(
        select(Application.status, func.count())
        .where(Application.applicant_id == applicant_id)
        .group_by(Application.status)
    ).all()
    return {str(status): count for status, count in rows}


def reject_other_pending(db: Session, gig_id: uuid.UUID, keep_application_id: uuid.UUID) -> None:
    """Accepting one applicant closes the door on the rest."""
    others = db.scalars(
        select(Application).where(
            Application.gig_id == gig_id,
            Application.id != keep_application_id,
            Application.status == ApplicationStatus.APPLIED,
        )
    ).unique()
    for application in others:
        application.status = ApplicationStatus.REJECTED


def reject_pending_for_gig(db: Session, gig_id: uuid.UUID) -> None:
    """A withdrawn or removed gig declines everyone still waiting on it."""
    pending = db.scalars(
        select(Application).where(
            Application.gig_id == gig_id, Application.status == ApplicationStatus.APPLIED
        )
    ).unique()
    for application in pending:
        application.status = ApplicationStatus.REJECTED
