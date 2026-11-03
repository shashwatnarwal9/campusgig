"""Promote an existing account to administrator.

    python -m app.scripts.make_admin someone@thapar.edu

Registration can never create an administrator (BR-7), so this is the only way
to get one. It changes nothing but the role of the named account.
"""

import argparse

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.user import User, UserRole


def main() -> None:
    parser = argparse.ArgumentParser(description="Promote an account to administrator")
    parser.add_argument("email")
    args = parser.parse_args()

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
        if user is None:
            raise SystemExit(f"No account with email {args.email}.")
        if user.role is UserRole.ADMIN:
            print(f"{user.email} is already an administrator.")
            return
        user.role = UserRole.ADMIN
        db.commit()
        print(f"{user.email} is now an administrator.")


if __name__ == "__main__":
    main()
