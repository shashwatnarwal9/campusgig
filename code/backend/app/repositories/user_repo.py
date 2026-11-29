import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.user import User, UserRole


def get_by_id(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def get_by_email(db: Session, email: str) -> User | None:
    # `email` is CITEXT, so this comparison is case-insensitive in the database.
    return db.scalar(select(User).where(User.email == email))


def get_by_roll_no(db: Session, roll_no: str) -> User | None:
    return db.scalar(select(User).where(User.roll_no == roll_no))


def create(
    db: Session,
    *,
    email: str,
    password_hash: str,
    roll_no: str,
    dept: str,
    batch: int,
) -> User:
    """Always creates a STUDENT. Role is never taken from caller input, so no
    request payload can mint an administrator."""
    user = User(
        email=email,
        password_hash=password_hash,
        roll_no=roll_no,
        dept=dept,
        batch=batch,
        role=UserRole.STUDENT,
    )
    db.add(user)
    db.flush()
    return user


def get_for_update(db: Session, user_id: uuid.UUID) -> User | None:
    return db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update(of=User)
        .execution_options(populate_existing=True)
    )


def count_admins(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User).where(User.role == UserRole.ADMIN)) or 0


def search(
    db: Session, *, q: str | None, role: UserRole | None, page: int, page_size: int
) -> tuple[list[User], int]:
    conditions = []
    if q:
        pattern = f"%{q}%"
        conditions.append(
            or_(User.email.ilike(pattern), User.roll_no.ilike(pattern), User.dept.ilike(pattern))
        )
    if role is not None:
        conditions.append(User.role == role)
    total = db.scalar(select(func.count()).select_from(User).where(*conditions)) or 0
    rows = db.scalars(
        select(User)
        .where(*conditions)
        .order_by(User.created_at.desc(), User.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(rows), total
