"""Milestone 5: accounts, balanced ledger, escrow hold and idempotency (SRS F7)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.errors import EscrowConflict, InsufficientFunds
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.application import Application, ApplicationStatus
from app.models.contract import Contract
from app.models.gig import Gig, GigState
from app.models.ledger import (
    Account,
    AccountKind,
    IdempotencyKey,
    LedgerEntry,
    LedgerReason,
    LedgerTransaction,
)
from app.models.user import User
from app.repositories import ledger_repo
from app.services import (
    application_service,
    escrow_service,
    idempotency_service,
    ledger_service,
)

GIGS = "/api/v1/gigs"
APPLICATIONS = "/api/v1/applications"
WALLET = "/api/v1/wallet"
DEPOSITS = f"{WALLET}/deposits"
PASSWORD = "CampusGig123"
BUDGET_PAISE = 4500_00


def error_code(response) -> str:
    return response.json()["detail"]["code"]


def make_student(db, email: str, roll_no: str) -> User:
    user = User(
        email=email,
        password_hash=hash_password(PASSWORD),
        roll_no=roll_no,
        dept="Computer Science",
        batch=2026,
    )
    db.add(user)
    db.commit()
    return user


def make_gig(client, *, budget: str = "4500.00", title: str = "Build a small internal dashboard"):
    response = client.post(
        GIGS,
        json={
            "title": title,
            "description": "A short brief that is comfortably past the minimum length for a gig.",
            "category": "DEVELOPMENT",
            "budget": budget,
            "deadline": (datetime.now(UTC) + timedelta(days=14)).isoformat(),
            "duration_days": 5,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def deposit(client, amount_paise: int, key: str | None = None):
    return client.post(
        DEPOSITS,
        json={"amount_paise": amount_paise},
        headers={"Idempotency-Key": key or f"deposit-{uuid.uuid4()}"},
    )


def apply(db, gig_id, worker: User) -> Application:
    application = Application(gig_id=gig_id, applicant_id=worker.id)
    db.add(application)
    db.commit()
    return application


def poster_of(db, email: str) -> User:
    return db.scalar(select(User).where(User.email == email))


def balances(db, user: User) -> dict[str, int]:
    db.expire_all()
    return ledger_service.balances(db, user)


def awarded_contract(client, logged_in, db) -> tuple[Contract, User, User]:
    poster = poster_of(db, logged_in()["email"])
    assert deposit(client, 10_000_00).status_code == 201
    gig = make_gig(client)
    worker = make_student(db, "worker@thapar.edu", "102100801")
    application = apply(db, gig["id"], worker)
    response = client.patch(f"{APPLICATIONS}/{application.id}", json={"status": "ACCEPTED"})
    assert response.status_code == 200, response.text
    db.expire_all()
    return db.scalar(select(Contract)), poster, worker


def raw_entry(conn, transaction_id, account_id, amount: int) -> None:
    conn.execute(
        text(
            "INSERT INTO ledger_entries (transaction_id, account_id, amount_paise) "
            "VALUES (:t, :a, :amount)"
        ),
        {"t": transaction_id, "a": account_id, "amount": amount},
    )


def raw_transaction(conn) -> uuid.UUID:
    return conn.execute(
        text("INSERT INTO ledger_transactions (reason) VALUES ('DEPOSIT') RETURNING id")
    ).scalar_one()


# --- accounts and deposits --------------------------------------------------


def test_registration_opens_an_available_and_a_held_account(client, logged_in, db):
    user = poster_of(db, logged_in()["email"])
    kinds = db.scalars(select(Account.kind).where(Account.owner_id == user.id)).all()
    assert sorted(kinds) == [AccountKind.AVAILABLE, AccountKind.HELD]
    assert client.get(WALLET).json() == {"available_paise": 0, "held_paise": 0}


def test_wallet_requires_a_session(client):
    assert client.get(WALLET).status_code == 401
    assert deposit(client, 100).status_code == 401


def test_deposit_credits_available_from_the_platform(client, logged_in, db):
    user = poster_of(db, logged_in()["email"])
    response = deposit(client, 2500_00)
    assert response.status_code == 201
    assert response.json() == {"available_paise": 2500_00, "held_paise": 0}

    transaction = db.scalar(select(LedgerTransaction))
    assert transaction.reason is LedgerReason.DEPOSIT
    assert transaction.actor_id == user.id
    amounts = {entry.account.kind: entry.amount_paise for entry in transaction.entries}
    assert amounts == {AccountKind.PLATFORM: -2500_00, AccountKind.AVAILABLE: 2500_00}

    statement = client.get(f"{WALLET}/entries").json()
    assert statement["total"] == 1
    assert statement["items"][0]["reason"] == "DEPOSIT"
    assert statement["items"][0]["amount_paise"] == 2500_00
    assert statement["items"][0]["gig_title"] is None


@pytest.mark.parametrize("amount", [0, -100, 12.5, "1250", 1_000_000_01, None])
def test_deposit_amount_must_be_positive_whole_paise_within_the_cap(client, logged_in, amount):
    logged_in()
    response = client.post(
        DEPOSITS, json={"amount_paise": amount}, headers={"Idempotency-Key": "k-1"}
    )
    assert response.status_code == 422


def test_deposit_requires_an_idempotency_key(client, logged_in):
    logged_in()
    response = client.post(DEPOSITS, json={"amount_paise": 100})
    assert response.status_code == 422
    too_long = client.post(
        DEPOSITS, json={"amount_paise": 100}, headers={"Idempotency-Key": "k" * 256}
    )
    assert too_long.status_code == 422


def test_repeated_deposit_key_replays_instead_of_paying_twice(client, logged_in, db):
    logged_in()
    first = deposit(client, 500_00, key="retry-me")
    second = deposit(client, 500_00, key="retry-me")
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json() == {"available_paise": 500_00, "held_paise": 0}
    assert db.scalar(select(func.count()).select_from(LedgerTransaction)) == 1
    assert client.get(WALLET).json()["available_paise"] == 500_00

    reused = deposit(client, 900_00, key="retry-me")
    assert reused.status_code == 422
    assert error_code(reused) == "idempotency_key_reused"
    assert db.scalar(select(func.count()).select_from(LedgerTransaction)) == 1


def test_idempotency_keys_are_scoped_per_user(client, logged_in, db):
    logged_in()
    assert deposit(client, 100_00, key="shared-key").status_code == 201
    client.post("/api/v1/auth/logout")
    logged_in(email="second@thapar.edu", roll_no="102100777")
    response = deposit(client, 300_00, key="shared-key")
    assert response.status_code == 201
    assert response.json()["available_paise"] == 300_00
    assert db.scalar(select(func.count()).select_from(IdempotencyKey)) == 2


def test_concurrent_requests_with_one_key_deposit_once(client, logged_in, db):
    user = poster_of(db, logged_in()["email"])
    start = Barrier(2)

    def attempt(_):
        with SessionLocal() as session:
            owner = session.get(User, user.id)
            start.wait(timeout=10)
            return idempotency_service.run(
                session,
                user=owner,
                key="same-key",
                endpoint="POST /wallet/deposits",
                payload={"amount_paise": 700_00},
                operation=lambda: (
                    ledger_service.deposit(session, owner, 700_00),
                    ledger_service.balances(session, owner),
                )[1],
            )

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(attempt, range(2)))

    assert results[0] == results[1] == {"available_paise": 700_00, "held_paise": 0}
    assert balances(db, user)["available_paise"] == 700_00
    assert db.scalar(select(func.count()).select_from(LedgerTransaction)) == 1


# --- escrow hold on award ---------------------------------------------------


def test_award_moves_the_agreed_amount_into_escrow(client, logged_in, db):
    contract, poster, worker = awarded_contract(client, logged_in, db)

    assert balances(db, poster) == {"available_paise": 5500_00, "held_paise": BUDGET_PAISE}
    assert balances(db, worker) == {"available_paise": 0, "held_paise": 0}

    hold = db.scalar(
        select(LedgerTransaction).where(LedgerTransaction.reason == LedgerReason.ESCROW_HOLD)
    )
    assert hold.contract_id == contract.id
    assert hold.actor_id == poster.id
    assert sum(entry.amount_paise for entry in hold.entries) == 0

    detail = client.get(f"/api/v1/contracts/{contract.id}").json()
    assert detail["escrow_held_paise"] == BUDGET_PAISE
    statement = client.get(f"{WALLET}/entries").json()["items"]
    held_entry = next(item for item in statement if item["account_kind"] == "HELD")
    assert held_entry["reason"] == "ESCROW_HOLD"
    assert held_entry["gig_title"] == "Build a small internal dashboard"


def test_award_without_funds_is_refused_and_changes_nothing(client, logged_in, db):
    logged_in()
    assert deposit(client, BUDGET_PAISE - 1).status_code == 201
    gig = make_gig(client)
    worker = make_student(db, "worker@thapar.edu", "102100801")
    other = make_student(db, "other@thapar.edu", "102100802")
    application = apply(db, gig["id"], worker)
    pending = apply(db, gig["id"], other)

    response = client.patch(f"{APPLICATIONS}/{application.id}", json={"status": "ACCEPTED"})
    assert response.status_code == 409
    assert error_code(response) == "insufficient_funds"

    db.expire_all()
    assert db.get(Application, application.id).status is ApplicationStatus.APPLIED
    assert db.get(Application, pending.id).status is ApplicationStatus.APPLIED
    assert db.get(Gig, uuid.UUID(gig["id"])).state is GigState.OPEN
    assert db.scalar(select(func.count()).select_from(Contract)) == 0
    assert client.get(WALLET).json() == {"available_paise": BUDGET_PAISE - 1, "held_paise": 0}

    # Topping up the last paisa makes the same award succeed.
    assert deposit(client, 1).status_code == 201
    retry = client.patch(f"{APPLICATIONS}/{application.id}", json={"status": "ACCEPTED"})
    assert retry.status_code == 200
    assert client.get(WALLET).json() == {"available_paise": 0, "held_paise": BUDGET_PAISE}


def test_repeated_award_key_replays_the_first_answer(client, logged_in, db):
    logged_in()
    assert deposit(client, 10_000_00).status_code == 201
    gig = make_gig(client)
    worker = make_student(db, "worker@thapar.edu", "102100801")
    application = apply(db, gig["id"], worker)
    url = f"{APPLICATIONS}/{application.id}"
    headers = {"Idempotency-Key": "award-once"}

    first = client.patch(url, json={"status": "ACCEPTED"}, headers=headers)
    second = client.patch(url, json={"status": "ACCEPTED"}, headers=headers)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert db.scalar(select(func.count()).select_from(LedgerTransaction)) == 2  # deposit + hold
    assert client.get(WALLET).json()["held_paise"] == BUDGET_PAISE

    # Without the key the same decision is a conflict, not a second hold.
    assert client.patch(url, json={"status": "ACCEPTED"}).status_code == 409
    # The key cannot be reused for a different decision.
    reused = client.patch(url, json={"status": "REJECTED"}, headers=headers)
    assert error_code(reused) == "idempotency_key_reused"


def test_failed_award_releases_its_idempotency_key(client, logged_in, db):
    logged_in()
    gig = make_gig(client)
    worker = make_student(db, "worker@thapar.edu", "102100801")
    application = apply(db, gig["id"], worker)
    url = f"{APPLICATIONS}/{application.id}"
    headers = {"Idempotency-Key": "try-again"}

    assert client.patch(url, json={"status": "ACCEPTED"}, headers=headers).status_code == 409
    assert db.scalar(select(func.count()).select_from(IdempotencyKey)) == 0
    assert deposit(client, BUDGET_PAISE).status_code == 201
    assert client.patch(url, json={"status": "ACCEPTED"}, headers=headers).status_code == 200


def test_concurrent_awards_cannot_spend_the_same_balance(client, logged_in, db):
    poster = poster_of(db, logged_in()["email"])
    assert deposit(client, BUDGET_PAISE).status_code == 201
    worker = make_student(db, "worker@thapar.edu", "102100801")
    application_ids = [
        apply(db, make_gig(client, title=f"Concurrent gig number {n}")["id"], worker).id
        for n in range(2)
    ]
    start = Barrier(2)

    def accept(application_id):
        with SessionLocal() as session:
            owner = session.get(User, poster.id)
            start.wait(timeout=10)
            try:
                application_service.set_status(
                    session, application_id, owner, ApplicationStatus.ACCEPTED
                )
                return "accepted"
            except InsufficientFunds:
                return "insufficient"

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(accept, application_ids))

    assert sorted(outcomes) == ["accepted", "insufficient"]
    assert balances(db, poster) == {"available_paise": 0, "held_paise": BUDGET_PAISE}
    assert db.scalar(select(func.count()).select_from(Contract)) == 1


# --- settlement edges (wired to the API in Milestone 6) ---------------------


def test_release_pays_the_worker_and_clears_the_hold(client, logged_in, db):
    contract, poster, worker = awarded_contract(client, logged_in, db)
    escrow_service.release(db, contract, poster)
    db.commit()

    assert balances(db, poster) == {"available_paise": 5500_00, "held_paise": 0}
    assert balances(db, worker) == {"available_paise": BUDGET_PAISE, "held_paise": 0}
    assert escrow_service.held_amount(db, contract) == 0

    with pytest.raises(EscrowConflict):
        escrow_service.refund(db, contract, poster)
    db.rollback()


def test_refund_returns_the_hold_to_the_poster(client, logged_in, db):
    contract, poster, worker = awarded_contract(client, logged_in, db)
    escrow_service.refund(db, contract, None)
    db.commit()
    assert balances(db, poster) == {"available_paise": 10_000_00, "held_paise": 0}
    assert balances(db, worker)["available_paise"] == 0


def test_split_writes_three_entries_that_clear_the_hold(client, logged_in, db):
    contract, poster, worker = awarded_contract(client, logged_in, db)
    worker_share = BUDGET_PAISE * 60 // 100
    transaction = escrow_service.split(db, contract, worker_share, poster)
    db.commit()

    assert transaction.reason is LedgerReason.ESCROW_SPLIT
    assert len(transaction.entries) == 3
    assert balances(db, worker)["available_paise"] == worker_share
    assert balances(db, poster) == {
        "available_paise": 5500_00 + BUDGET_PAISE - worker_share,
        "held_paise": 0,
    }

    for bad_share in (-1, BUDGET_PAISE + 1, 10.5):
        with pytest.raises(ValueError):
            escrow_service.split(db, contract, bad_share, poster)


def test_a_contract_can_be_held_and_settled_only_once(client, logged_in, db):
    contract, poster, _ = awarded_contract(client, logged_in, db)
    with pytest.raises(EscrowConflict):
        escrow_service.hold(db, contract, poster)
    db.rollback()

    escrow_service.release(db, contract, poster)
    db.commit()

    # Bypass the service guard: the partial unique index still refuses a second
    # settlement for the same contract.
    available = ledger_repo.get_user_account(db, poster.id, AccountKind.AVAILABLE)
    held = ledger_repo.get_user_account(db, poster.id, AccountKind.HELD)
    with pytest.raises(IntegrityError):
        ledger_service.post(
            db,
            reason=LedgerReason.ESCROW_REFUND,
            entries=[(available.id, -1), (held.id, 1)],
            contract_id=contract.id,
        )
    db.rollback()


# --- the database enforces the accounting rules ------------------------------


@pytest.mark.parametrize(
    "entries", [[], [(1,)], [(5,), (-4,)]], ids=["empty", "single-entry", "nonzero-sum"]
)
def test_unbalanced_transactions_are_rejected_at_commit(db, entries):
    platform = ledger_repo.get_platform_account(db)
    db.commit()
    with pytest.raises(DBAPIError, match="unbalanced"):
        with SessionLocal() as session, session.begin():
            conn = session.connection()
            transaction_id = raw_transaction(conn)
            for (amount,) in entries:
                raw_entry(conn, transaction_id, platform.id, amount)
            # Each statement succeeded; only the deferred check at commit fails.
    assert db.scalar(select(func.count()).select_from(LedgerTransaction)) == 0


def test_student_accounts_cannot_be_overdrawn(client, logged_in, db):
    user = poster_of(db, logged_in()["email"])
    available = ledger_repo.get_user_account(db, user.id, AccountKind.AVAILABLE)
    held = ledger_repo.get_user_account(db, user.id, AccountKind.HELD)
    db.commit()
    with pytest.raises(DBAPIError, match="overdrawn"):
        with SessionLocal() as session, session.begin():
            conn = session.connection()
            transaction_id = raw_transaction(conn)
            raw_entry(conn, transaction_id, available.id, -100)
            raw_entry(conn, transaction_id, held.id, 100)


def test_ledger_rows_are_append_only(client, logged_in, db):
    logged_in()
    assert deposit(client, 100_00).status_code == 201
    entry = db.scalar(select(LedgerEntry))

    entry.amount_paise = 999_99
    with pytest.raises(DBAPIError, match="append-only"):
        db.commit()
    db.rollback()

    for statement in ("DELETE FROM ledger_entries", "DELETE FROM ledger_transactions"):
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text(statement))
        db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("TRUNCATE ledger_entries CASCADE"))
    db.rollback()
    assert db.scalar(select(func.count()).select_from(LedgerEntry)) == 2


def test_post_refuses_unbalanced_or_fractional_entries(db):
    platform = ledger_repo.get_platform_account(db)
    for entries in ([(platform.id, 5)], [(platform.id, 5), (platform.id, -4)]):
        with pytest.raises(ValueError):
            ledger_service.post(db, reason=LedgerReason.DEPOSIT, entries=entries)
    with pytest.raises(ValueError):
        ledger_service.post(
            db, reason=LedgerReason.DEPOSIT, entries=[(platform.id, 1.5), (platform.id, -1.5)]
        )
    db.rollback()
