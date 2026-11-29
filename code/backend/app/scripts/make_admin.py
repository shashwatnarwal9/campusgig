"""Bootstrap the first administrator.

    python -m app.scripts.make_admin someone@thapar.edu

Registration can never create an administrator (BR-7). FR-2.8 says that
administrator capability is assigned by an existing administrator, through
Admin > Users, and is auditable. This script exists for the one case that rule
cannot cover: the very first administrator. Once any administrator exists it
refuses unless --force is given, and every promotion it makes is written to the
audit log with no actor and `"via": "cli"`.
"""

import argparse

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.audit import AuditAction
from app.models.user import User, UserRole
from app.repositories import audit_repo, user_repo


def promote(email: str, *, force: bool = False) -> str:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email.strip().lower()))
        if user is None:
            raise SystemExit(f"No account with email {email}.")
        if user.role is UserRole.ADMIN:
            return f"{user.email} is already an administrator."
        if user_repo.count_admins(db) > 0 and not force:
            raise SystemExit(
                "An administrator already exists. Promote accounts from Admin > Users so the "
                "change is made by an administrator, or pass --force."
            )
        user.role = UserRole.ADMIN
        audit_repo.record(
            db,
            action=AuditAction.ROLE_CHANGED,
            target_type="user",
            target_id=user.id,
            actor_id=None,
            details={
                "from": UserRole.STUDENT.value,
                "to": UserRole.ADMIN.value,
                "roll_no": user.roll_no,
                "via": "cli",
            },
        )
        db.commit()
        return f"{user.email} is now an administrator."


def main() -> None:
    parser = argparse.ArgumentParser(description="Promote an account to administrator")
    parser.add_argument("email")
    parser.add_argument(
        "--force", action="store_true", help="promote even though an administrator exists"
    )
    args = parser.parse_args()
    print(promote(args.email, force=args.force))


if __name__ == "__main__":
    main()
