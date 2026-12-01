from sqlalchemy.orm import Session

from app.repositories import ledger_repo


def test_platform_account_lookup_survives_generic_plans(db: Session) -> None:
    # psycopg prepares a statement after 5 runs; PostgreSQL switches to a generic
    # plan ~5 runs later. With a bound partial-index predicate, ON CONFLICT
    # inference then fails (call 11). Any long-lived connection hits this.
    ids = {ledger_repo.get_platform_account(db).id for _ in range(15)}
    assert len(ids) == 1
