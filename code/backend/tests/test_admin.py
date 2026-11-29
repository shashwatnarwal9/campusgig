"""Milestone 8: takedowns, administrator roles, the audit log, ledger
reconciliation (FR-8.8, FR-2.8, NFR-20) and platform statistics."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.models.application import Application, ApplicationStatus
from app.models.audit import AuditEntry
from app.models.gig import Gig, GigState
from app.models.ledger import AccountKind
from app.models.user import User, UserRole
from app.repositories import ledger_repo
from app.scripts import make_admin
from app.services import sweeper_service
from tests.test_delivery import (
    ADMIN,
    PASSWORD,
    POSTER,
    WORKER,
    awarded,
    deliver,
    login,
    make_student,
)

GIGS = "/api/v1/gigs"
CONTRACTS = "/api/v1/contracts"
ADMIN_EMAIL = "admin@thapar.edu"


def error_code(response) -> str:
    return response.json()["detail"]["code"]


def actions(db) -> list[str]:
    db.expire_all()
    return list(db.scalars(select(AuditEntry.action).order_by(AuditEntry.created_at)))


def an_admin(db) -> User:
    return make_student(db, ADMIN_EMAIL, "102100099", admin=True)


def open_gig(client, db) -> tuple[dict, User, User]:
    """A poster's open gig with one pending applicant. Ends logged in as nobody."""
    poster = make_student(db, POSTER, "102100001")
    worker = make_student(db, WORKER, "102100002")
    login(client, POSTER)
    gig = client.post(
        GIGS,
        json={
            "title": "Sell exam answers for cash",
            "description": "A short brief that is comfortably past the minimum length for a gig.",
            "category": "OTHER",
            "budget": "500.00",
            "deadline": (datetime.now(UTC) + timedelta(days=3)).isoformat(),
        },
    ).json()
    login(client, WORKER)
    client.post(f"{GIGS}/{gig['id']}/apply", json={})
    client.post("/api/v1/auth/logout")
    return gig, poster, worker


# --- FR-8.8: takedowns ----------------------------------------------------------------


def test_admin_takes_down_a_prohibited_gig(client, db):
    gig, _, _ = open_gig(client, db)
    admin = an_admin(db)
    login(client, ADMIN_EMAIL)
    response = client.post(
        f"{ADMIN}/gigs/{gig['id']}/takedown", json={"reason": "Academic dishonesty is prohibited."}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["state"] == "TAKEN_DOWN"
    assert body["takedown_reason"] == "Academic dishonesty is prohibited."

    db.expire_all()
    stored = db.get(Gig, uuid.UUID(gig["id"]))
    assert stored.taken_down_by_id == admin.id
    application = db.scalar(select(Application))
    assert application.status is ApplicationStatus.REJECTED

    entry = db.scalar(select(AuditEntry).where(AuditEntry.action == "GIG_TAKEN_DOWN"))
    assert entry.actor_id == admin.id
    assert entry.target_id == stored.id
    assert entry.details["reason"] == "Academic dishonesty is prohibited."


def test_taken_down_gig_leaves_the_board_but_its_poster_sees_why(client, db):
    gig, _, _ = open_gig(client, db)
    an_admin(db)
    login(client, ADMIN_EMAIL)
    client.post(f"{ADMIN}/gigs/{gig['id']}/takedown", json={"reason": "Not allowed on campus."})

    login(client, WORKER)
    assert client.get(GIGS).json()["total"] == 0
    assert client.get(f"{GIGS}/{gig['id']}").status_code == 404
    late = client.post(f"{GIGS}/{gig['id']}/apply", json={})
    assert late.status_code == 409

    login(client, POSTER)
    seen = client.get(f"{GIGS}/{gig['id']}").json()
    assert seen["state"] == "TAKEN_DOWN"
    assert seen["takedown_reason"] == "Not allowed on campus."
    # The poster cannot quietly edit it back onto the board.
    edit = client.patch(f"{GIGS}/{gig['id']}", json={"title": "Totally fine gig now"})
    assert edit.status_code == 409


def test_only_admins_take_down(client, db):
    gig, _, _ = open_gig(client, db)
    login(client, WORKER)
    response = client.post(
        f"{ADMIN}/gigs/{gig['id']}/takedown", json={"reason": "I just do not like it."}
    )
    assert response.status_code == 403
    assert error_code(response) == "admin_only"


def test_takedown_needs_a_reason(client, db):
    gig, _, _ = open_gig(client, db)
    an_admin(db)
    login(client, ADMIN_EMAIL)
    for reason in ("", "short", "   padded   "):
        response = client.post(f"{ADMIN}/gigs/{gig['id']}/takedown", json={"reason": reason})
        assert response.status_code == 422, reason


def test_awarded_gig_cannot_be_taken_down(client, db):
    contract, _, _ = awarded(client, db)
    an_admin(db)
    login(client, ADMIN_EMAIL)
    response = client.post(
        f"{ADMIN}/gigs/{contract.gig_id}/takedown", json={"reason": "Too late for a takedown."}
    )
    assert response.status_code == 409
    assert error_code(response) == "gig_cannot_be_taken_down"


def test_takedown_of_unknown_gig_is_404(client, db):
    an_admin(db)
    login(client, ADMIN_EMAIL)
    response = client.post(
        f"{ADMIN}/gigs/{uuid.uuid4()}/takedown", json={"reason": "Does not exist at all."}
    )
    assert response.status_code == 404


def test_admin_can_read_a_closed_gig_a_student_cannot(client, db):
    contract, _, _ = awarded(client, db)
    make_student(db, "stranger@thapar.edu", "102100009")
    login(client, "stranger@thapar.edu")
    assert client.get(f"{GIGS}/{contract.gig_id}").status_code == 404
    an_admin(db)
    login(client, ADMIN_EMAIL)
    assert client.get(f"{GIGS}/{contract.gig_id}").status_code == 200


# --- FR-2.8: administrator roles ----------------------------------------------------------


def test_admin_grants_and_revokes_admin_and_both_are_audited(client, db):
    admin = an_admin(db)
    student = make_student(db, "student@thapar.edu", "102100005")
    login(client, ADMIN_EMAIL)

    granted = client.post(f"{ADMIN}/users/{student.id}/role", json={"role": "ADMIN"})
    assert granted.status_code == 200
    assert granted.json()["role"] == "ADMIN"
    revoked = client.post(f"{ADMIN}/users/{student.id}/role", json={"role": "STUDENT"})
    assert revoked.json()["role"] == "STUDENT"

    db.expire_all()
    entries = list(
        db.scalars(
            select(AuditEntry)
            .where(AuditEntry.action == "ROLE_CHANGED")
            .order_by(AuditEntry.created_at)
        )
    )
    assert [(e.details["from"], e.details["to"]) for e in entries] == [
        ("STUDENT", "ADMIN"),
        ("ADMIN", "STUDENT"),
    ]
    assert all(e.actor_id == admin.id and e.target_id == student.id for e in entries)


def test_setting_the_same_role_writes_nothing(client, db):
    an_admin(db)
    student = make_student(db, "student@thapar.edu", "102100005")
    login(client, ADMIN_EMAIL)
    same = client.post(f"{ADMIN}/users/{student.id}/role", json={"role": "STUDENT"})
    assert same.status_code == 200
    assert "ROLE_CHANGED" not in actions(db)


def test_students_cannot_assign_roles(client, db):
    student = make_student(db, "student@thapar.edu", "102100005")
    login(client, "student@thapar.edu")
    response = client.post(f"{ADMIN}/users/{student.id}/role", json={"role": "ADMIN"})
    assert response.status_code == 403
    db.expire_all()
    assert db.get(User, student.id).role is UserRole.STUDENT


def test_admin_cannot_change_their_own_role(client, db):
    admin = an_admin(db)
    login(client, ADMIN_EMAIL)
    response = client.post(f"{ADMIN}/users/{admin.id}/role", json={"role": "STUDENT"})
    assert response.status_code == 409
    assert error_code(response) == "cannot_change_own_role"


def test_role_change_for_unknown_user_is_404(client, db):
    an_admin(db)
    login(client, ADMIN_EMAIL)
    response = client.post(f"{ADMIN}/users/{uuid.uuid4()}/role", json={"role": "ADMIN"})
    assert response.status_code == 404


def test_admin_lists_and_searches_users_with_emails(client, db):
    an_admin(db)
    make_student(db, "alpha@thapar.edu", "102100011")
    make_student(db, "beta@thapar.edu", "102100012")
    login(client, ADMIN_EMAIL)

    everyone = client.get(f"{ADMIN}/users").json()
    assert everyone["total"] == 3
    found = client.get(f"{ADMIN}/users", params={"q": "alpha"}).json()
    assert [u["email"] for u in found["items"]] == ["alpha@thapar.edu"]
    admins = client.get(f"{ADMIN}/users", params={"role": "ADMIN"}).json()
    assert [u["email"] for u in admins["items"]] == [ADMIN_EMAIL]
    assert "password_hash" not in found["items"][0]


def test_students_cannot_list_users(client, db):
    make_student(db, "student@thapar.edu", "102100005")
    login(client, "student@thapar.edu")
    assert client.get(f"{ADMIN}/users").status_code == 403


def test_cli_bootstraps_only_the_first_admin(db):
    first = make_student(db, "first@thapar.edu", "102100021")
    second = make_student(db, "second@thapar.edu", "102100022")

    assert "now an administrator" in make_admin.promote("first@thapar.edu")
    with pytest.raises(SystemExit, match="already exists"):
        make_admin.promote("second@thapar.edu")
    assert "now an administrator" in make_admin.promote("second@thapar.edu", force=True)

    db.expire_all()
    assert db.get(User, first.id).role is UserRole.ADMIN
    assert db.get(User, second.id).role is UserRole.ADMIN
    entries = list(db.scalars(select(AuditEntry).where(AuditEntry.action == "ROLE_CHANGED")))
    assert len(entries) == 2
    assert all(entry.actor_id is None and entry.details["via"] == "cli" for entry in entries)


# --- NFR-20: the audit log ------------------------------------------------------------------


def test_every_money_movement_is_audited(client, db):
    contract, poster, worker = awarded(client, db)
    login(client, WORKER)
    deliver(client, contract.id)
    login(client, POSTER)
    client.post(f"{CONTRACTS}/{contract.id}/confirm")

    assert actions(db) == ["LEDGER_DEPOSIT", "LEDGER_ESCROW_HOLD", "LEDGER_ESCROW_RELEASE"]
    hold = db.scalar(select(AuditEntry).where(AuditEntry.action == "LEDGER_ESCROW_HOLD"))
    assert hold.actor_id == poster.id
    assert hold.details["contract_id"] == str(contract.id)
    assert hold.details["amount_paise"] == contract.amount_paise
    assert sorted(entry["kind"] for entry in hold.details["entries"]) == ["AVAILABLE", "HELD"]


def test_system_release_is_audited_with_no_actor(client, db):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    deliver(client, contract.id)
    sweeper_service.sweep(db, now=datetime.now(UTC) + timedelta(days=30))
    release = db.scalar(select(AuditEntry).where(AuditEntry.action == "LEDGER_ESCROW_RELEASE"))
    assert release is not None
    assert release.actor_id is None


def test_dispute_ruling_is_audited(client, db):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    deliver(client, contract.id)
    client.post(f"{CONTRACTS}/{contract.id}/dispute", json={"reason": "Work did not match."})
    admin = an_admin(db)
    login(client, ADMIN_EMAIL)
    dispute_id = client.get(f"{ADMIN}/disputes").json()["items"][0]["id"]
    client.post(
        f"{ADMIN}/disputes/{dispute_id}/resolve",
        json={"outcome": "SPLIT", "worker_share_paise": 2000_00, "note": "Half the work done."},
    )
    assert actions(db)[-2:] == ["LEDGER_ESCROW_SPLIT", "DISPUTE_RESOLVED"]
    ruling = db.scalar(select(AuditEntry).where(AuditEntry.action == "DISPUTE_RESOLVED"))
    assert ruling.actor_id == admin.id
    assert ruling.details["worker_share_paise"] == 2000_00


def test_audit_log_is_append_only(client, db):
    awarded(client, db)
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("UPDATE audit_log SET action = 'TAMPERED'"))
    db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("DELETE FROM audit_log"))
    db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("TRUNCATE audit_log"))
    db.rollback()
    assert db.scalar(select(func.count()).select_from(AuditEntry)) == 2


def test_admin_reads_the_audit_log_filtered(client, db):
    awarded(client, db)
    an_admin(db)
    login(client, ADMIN_EMAIL)
    everything = client.get(f"{ADMIN}/audit").json()
    assert everything["total"] == 2
    assert everything["items"][0]["action"] == "LEDGER_ESCROW_HOLD"  # newest first
    assert everything["items"][0]["actor"]["roll_no"] == "102100001"
    assert client.get(f"{ADMIN}/audit", params={"group": "admin"}).json()["total"] == 0
    deposits = client.get(f"{ADMIN}/audit", params={"action": "LEDGER_DEPOSIT"}).json()
    assert deposits["total"] == 1
    assert client.get(f"{ADMIN}/audit", params={"action": "bad action"}).status_code == 422


def test_students_cannot_read_the_audit_log(client, db):
    awarded(client, db)
    assert client.get(f"{ADMIN}/audit").status_code == 403


# --- FR-8.8: reconciliation ---------------------------------------------------------------


def reconcile(client) -> dict:
    response = client.post(f"{ADMIN}/reconciliation")
    assert response.status_code == 200, response.text
    return response.json()


def test_reconciliation_passes_on_a_consistent_ledger(client, db):
    # One contract released, a second still in escrow.
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    deliver(client, contract.id)
    login(client, POSTER)
    client.post(f"{CONTRACTS}/{contract.id}/confirm")
    gig = client.post(
        GIGS,
        json={
            "title": "Second piece of work",
            "description": "A short brief that is comfortably past the minimum length for a gig.",
            "category": "WRITING",
            "budget": "1000.00",
            "deadline": (datetime.now(UTC) + timedelta(days=10)).isoformat(),
        },
    ).json()
    worker = db.scalar(select(User).where(User.email == WORKER))
    application = Application(gig_id=gig["id"], applicant_id=worker.id)
    db.add(application)
    db.commit()
    client.patch(f"/api/v1/applications/{application.id}", json={"status": "ACCEPTED"})

    an_admin(db)
    login(client, ADMIN_EMAIL)
    report = reconcile(client)
    failed = [check for check in report["checks"] if not check["ok"]]
    assert report["ok"] is True, failed
    assert report["totals"]["deposited_paise"] == 10_000_00
    assert report["totals"]["held_paise"] == 1000_00
    assert report["totals"]["escrow_owed_paise"] == 1000_00
    assert report["totals"]["platform_paise"] == -10_000_00
    assert report["contract_mismatches"] == []

    run = db.scalar(select(AuditEntry).where(AuditEntry.action == "RECONCILIATION_RUN"))
    assert run.details["ok"] is True


def test_reconciliation_catches_money_moved_behind_the_contracts_back(client, db):
    """A balanced transaction written straight to the database, bypassing the
    escrow service, pays the worker while the contract is still live. Every
    database rule holds, so only reconciliation can notice."""
    contract, poster, worker = awarded(client, db)
    held = ledger_repo.get_user_account(db, poster.id, AccountKind.HELD)
    paid = ledger_repo.get_user_account(db, worker.id, AccountKind.AVAILABLE)
    txn = db.execute(
        text(
            "INSERT INTO ledger_transactions (reason, contract_id) "
            "VALUES ('ESCROW_RELEASE', :c) RETURNING id"
        ),
        {"c": contract.id},
    ).scalar()
    db.execute(
        text(
            "INSERT INTO ledger_entries (transaction_id, account_id, amount_paise) "
            "VALUES (:t, :held, :neg), (:t, :paid, :pos)"
        ),
        {
            "t": txn,
            "held": held.id,
            "paid": paid.id,
            "neg": -contract.amount_paise,
            "pos": contract.amount_paise,
        },
    )
    db.commit()

    an_admin(db)
    login(client, ADMIN_EMAIL)
    report = reconcile(client)
    assert report["ok"] is False
    failed = {check["code"] for check in report["checks"] if not check["ok"]}
    assert failed == {
        "escrow_matches_live_contracts",
        "contracts_with_wrong_escrow",
        "held_accounts_with_wrong_balance",
        "contracts_with_wrong_settlements",
    }
    mismatch = report["contract_mismatches"][0]
    assert mismatch["contract_id"] == str(contract.id)
    assert mismatch["expected_held_paise"] == contract.amount_paise
    assert mismatch["actual_held_paise"] == 0
    assert report["account_mismatches"][0]["roll_no"] == poster.roll_no

    run = db.scalar(select(AuditEntry).where(AuditEntry.action == "RECONCILIATION_RUN"))
    assert run.details["ok"] is False
    assert "contracts_with_wrong_escrow" in run.details["failed_checks"]


def test_reconciliation_on_an_empty_platform(client, db):
    an_admin(db)
    login(client, ADMIN_EMAIL)
    assert reconcile(client)["ok"] is True


def test_students_cannot_run_reconciliation(client, db):
    make_student(db, "student@thapar.edu", "102100005")
    login(client, "student@thapar.edu")
    assert client.post(f"{ADMIN}/reconciliation").status_code == 403


# --- platform statistics ----------------------------------------------------------------------


def test_stats_count_registered_users_live(client, db, register_user):
    make_student(db, "one@thapar.edu", "102100031")
    login(client, "one@thapar.edu")
    first = client.get("/api/v1/stats").json()
    assert first["registered_users"] == 1
    assert first["new_users_7d"] == 1

    register_user(email="two@thapar.edu", roll_no="102100032")
    second = client.get("/api/v1/stats").json()
    assert second["registered_users"] == 2


def test_stats_reflect_gigs_and_contracts(client, db):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    deliver(client, contract.id)
    login(client, POSTER)
    client.post(f"{CONTRACTS}/{contract.id}/confirm")
    client.post(f"{CONTRACTS}/{contract.id}/ratings", json={"score": 5})
    stats = client.get("/api/v1/stats").json()
    assert stats == {
        "registered_users": 2,
        "new_users_7d": 2,
        "open_gigs": 0,
        "gigs_posted": 1,
        "contracts_live": 0,
        "contracts_completed": 1,
        "ratings": 1,
        "average_rating": 5.0,
    }


def test_stats_need_a_session(client):
    assert client.get("/api/v1/stats").status_code == 401


def test_admin_overview_adds_breakdowns(client, db):
    awarded(client, db)
    an_admin(db)
    login(client, ADMIN_EMAIL)
    overview = client.get(f"{ADMIN}/stats").json()
    assert overview["users_by_role"] == {"STUDENT": 2, "ADMIN": 1}
    assert overview["contracts_by_status"] == {"ACCEPTED": 1}
    assert overview["escrow_held_paise"] == 4500_00
    assert overview["deposited_paise"] == 10_000_00
    assert overview["registered_users"] == 3


def test_students_cannot_read_the_admin_overview(client, db):
    awarded(client, db)
    assert client.get(f"{ADMIN}/stats").status_code == 403


def test_gig_state_survives_as_an_enum(db):
    assert {state.value for state in GigState} == {"OPEN", "CLOSED", "WITHDRAWN", "TAKEN_DOWN"}
    assert PASSWORD  # shared fixture constant is importable
