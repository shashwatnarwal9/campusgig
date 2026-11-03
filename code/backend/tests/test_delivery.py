"""Milestone 6: deliverables, review, disputes, the sweeper and admin rulings
(SRS Figure 3.1 transitions 2 to 11, FR-6.5, FR-6.6, FR-8.1 to FR-8.5)."""

import hashlib
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.core.config import settings
from app.core.errors import InvalidSignature, InvalidStatusTransition
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.application import Application, ApplicationStatus
from app.models.contract import Contract, ContractStatus, ContractStatusHistory
from app.models.delivery import Deliverable, Dispute
from app.models.ledger import LedgerReason, LedgerTransaction
from app.models.user import User, UserRole
from app.services import delivery_service, ledger_service, sweeper_service

GIGS = "/api/v1/gigs"
CONTRACTS = "/api/v1/contracts"
ADMIN = "/api/v1/admin"
PASSWORD = "CampusGig123"
POSTER = "poster@thapar.edu"
WORKER = "worker@thapar.edu"
AMOUNT = 4500_00
FILE = b"Final report, version one.\n" * 50


def error_code(response) -> str:
    return response.json()["detail"]["code"]


def make_student(db, email: str, roll_no: str, *, admin: bool = False) -> User:
    user = User(
        email=email,
        password_hash=hash_password(PASSWORD),
        roll_no=roll_no,
        dept="Computer Science",
        batch=2026,
        role=UserRole.ADMIN if admin else UserRole.STUDENT,
    )
    db.add(user)
    db.commit()
    return user


def login(client, email: str) -> None:
    client.post("/api/v1/auth/logout")
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text


def awarded(client, db) -> tuple[Contract, User, User]:
    """A funded poster awards a gig to a worker; the client ends logged in as the poster."""
    poster = make_student(db, POSTER, "102100001")
    worker = make_student(db, WORKER, "102100002")
    login(client, POSTER)
    deposit = client.post(
        "/api/v1/wallet/deposits",
        json={"amount_paise": 10_000_00},
        headers={"Idempotency-Key": f"fund-{uuid.uuid4()}"},
    )
    assert deposit.status_code == 201
    gig = client.post(
        GIGS,
        json={
            "title": "Write a project report",
            "description": "A short brief that is comfortably past the minimum length for a gig.",
            "category": "WRITING",
            "budget": "4500.00",
            "deadline": (datetime.now(UTC) + timedelta(days=10)).isoformat(),
        },
    ).json()
    application = Application(gig_id=gig["id"], applicant_id=worker.id)
    db.add(application)
    db.commit()
    accepted = client.patch(f"/api/v1/applications/{application.id}", json={"status": "ACCEPTED"})
    assert accepted.status_code == 200, accepted.text
    db.expire_all()
    return db.scalar(select(Contract)), poster, worker


def upload(client, contract_id, content: bytes = FILE) -> dict:
    ticket = client.post(f"{CONTRACTS}/{contract_id}/deliverables/upload-url")
    assert ticket.status_code == 200, ticket.text
    ticket = ticket.json()
    put = client.put(ticket["url"], content=content)
    assert put.status_code == 201, put.text
    return {**ticket, **put.json()}


def deliver(client, contract_id, content: bytes = FILE, filename: str = "report.pdf"):
    stored = upload(client, contract_id, content)
    return client.post(
        f"{CONTRACTS}/{contract_id}/deliverables",
        json={
            "object_key": stored["object_key"],
            "sha256": hashlib.sha256(content).hexdigest(),
            "filename": filename,
            "note": "First draft for review.",
        },
    )


def balances(db, user: User) -> dict[str, int]:
    db.expire_all()
    return ledger_service.balances(db, user)


def status_of(db, contract: Contract) -> ContractStatus:
    db.expire_all()
    return db.get(Contract, contract.id).status


# --- delivery and confirmation (transitions 2 and 5) --------------------------


def test_deliver_then_confirm_pays_the_worker(client, db):
    contract, poster, worker = awarded(client, db)
    login(client, WORKER)
    delivered = deliver(client, contract.id)
    assert delivered.status_code == 201, delivered.text
    body = delivered.json()
    assert body["status"] == "DELIVERED"
    assert body["deliverables"][0]["sha256"] == hashlib.sha256(FILE).hexdigest()
    assert body["deliverables"][0]["filename"] == "report.pdf"
    assert body["deliverables"][0]["size_bytes"] == len(FILE)
    window = datetime.fromisoformat(body["confirmation_deadline"]) - datetime.now(UTC)
    assert timedelta(hours=settings.confirmation_window_hours - 1) < window
    assert body["escrow_held_paise"] == AMOUNT

    login(client, POSTER)
    confirmed = client.post(f"{CONTRACTS}/{contract.id}/confirm")
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "RELEASED"
    assert confirmed.json()["escrow_held_paise"] == 0
    assert confirmed.json()["confirmation_deadline"] is None
    assert [event["new_status"] for event in confirmed.json()["history"]] == [
        "ACCEPTED",
        "DELIVERED",
        "RELEASED",
    ]

    assert balances(db, worker) == {"available_paise": AMOUNT, "held_paise": 0}
    assert balances(db, poster) == {"available_paise": 10_000_00 - AMOUNT, "held_paise": 0}
    assert db.get(Application, contract.application_id).status is ApplicationStatus.COMPLETED

    login(client, WORKER)
    summary = client.get("/api/v1/applications/me").json()["summary"]
    assert float(summary["earned"]) == 4500.0
    assert float(summary["in_progress_value"]) == 0.0


def test_only_the_worker_uploads_and_only_while_work_is_due(client, db):
    contract, _, _ = awarded(client, db)
    upload_url = f"{CONTRACTS}/{contract.id}/deliverables/upload-url"
    assert error_code(client.post(upload_url)) == "not_contract_worker"

    make_student(db, "stranger@thapar.edu", "102100009")
    login(client, "stranger@thapar.edu")
    assert client.post(upload_url).status_code == 404

    login(client, WORKER)
    assert deliver(client, contract.id).status_code == 201
    # Delivered work waits for review; another upload is not on the diagram.
    assert client.post(upload_url).status_code == 409


def test_in_progress_value_tracks_unsettled_contracts(client, db):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    summary = client.get("/api/v1/applications/me").json()["summary"]
    assert float(summary["in_progress_value"]) == 4500.0
    assert float(summary["earned"]) == 0.0


def test_confirm_is_poster_only_and_needs_delivered_work(client, db):
    contract, _, _ = awarded(client, db)
    early = client.post(f"{CONTRACTS}/{contract.id}/confirm")
    assert early.status_code == 409
    assert error_code(early) == "invalid_status_transition"

    login(client, WORKER)
    deliver(client, contract.id)
    assert error_code(client.post(f"{CONTRACTS}/{contract.id}/confirm")) == "not_contract_poster"


def test_confirm_twice_settles_once_and_a_key_replays(client, db):
    contract, _, worker = awarded(client, db)
    login(client, WORKER)
    deliver(client, contract.id)
    login(client, POSTER)
    url = f"{CONTRACTS}/{contract.id}/confirm"
    headers = {"Idempotency-Key": "confirm-1"}

    first = client.post(url, headers=headers)
    replay = client.post(url, headers=headers)
    assert first.status_code == replay.status_code == 200
    assert first.json() == replay.json()
    assert client.post(url).status_code == 409
    releases = db.scalar(
        select(func.count())
        .select_from(LedgerTransaction)
        .where(LedgerTransaction.reason == LedgerReason.ESCROW_RELEASE)
    )
    assert releases == 1
    assert balances(db, worker)["available_paise"] == AMOUNT


# --- the signed object store ---------------------------------------------------


def test_upload_link_rejects_tampering_reuse_and_size(client, db, monkeypatch):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    ticket = client.post(f"{CONTRACTS}/{contract.id}/deliverables/upload-url").json()
    parts = urlsplit(ticket["url"])
    query = {k: v[0] for k, v in parse_qs(parts.query).items()}

    tampered = client.put(parts.path, params={**query, "signature": "0" * 64}, content=FILE)
    assert tampered.status_code == 403
    assert error_code(tampered) == "invalid_signature"
    other_key = parts.path.rsplit("/", 1)[0] + "/" + uuid.uuid4().hex
    assert client.put(other_key, params=query, content=FILE).status_code == 403
    traversal = "/api/v1/storage/contracts/../../etc/passwd"
    assert client.put(traversal, params=query, content=FILE).status_code in (403, 404)
    # A signed upload address is not a download address.
    assert client.get(ticket["url"]).status_code == 403

    monkeypatch.setattr(settings, "max_deliverable_bytes", 10)
    assert client.put(ticket["url"], content=FILE).status_code == 413
    monkeypatch.undo()

    assert client.put(ticket["url"], content=FILE).status_code == 201
    second = client.put(ticket["url"], content=b"replacement evidence")
    assert second.status_code == 409
    assert error_code(second) == "object_already_exists"


def test_expired_upload_link_is_refused(client, db, monkeypatch):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    monkeypatch.setattr(settings, "signed_url_ttl_seconds", -1)
    ticket = client.post(f"{CONTRACTS}/{contract.id}/deliverables/upload-url").json()
    assert client.put(ticket["url"], content=FILE).status_code == 403


def test_submit_checks_the_stored_file_against_the_claimed_hash(client, db):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    submit = f"{CONTRACTS}/{contract.id}/deliverables"
    stored = upload(client, contract.id)
    claim = {"object_key": stored["object_key"], "filename": "report.pdf"}

    mismatch = client.post(submit, json={**claim, "sha256": "a" * 64})
    assert mismatch.status_code == 422
    assert error_code(mismatch) == "deliverable_hash_mismatch"

    missing = client.post(
        submit,
        json={
            **claim,
            "object_key": f"contracts/{contract.id.hex}/{uuid.uuid4().hex}",
            "sha256": "a" * 64,
        },
    )
    assert error_code(missing) == "upload_not_found"
    foreign = client.post(
        submit,
        json={
            **claim,
            "object_key": f"contracts/{uuid.uuid4().hex}/{uuid.uuid4().hex}",
            "sha256": "a" * 64,
        },
    )
    assert error_code(foreign) == "upload_not_found"
    assert status_of(db, contract) is ContractStatus.ACCEPTED

    ok = client.post(submit, json={**claim, "sha256": hashlib.sha256(FILE).hexdigest().upper()})
    assert ok.status_code == 201


def test_display_filename_is_stripped_of_paths(client, db):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    response = deliver(client, contract.id, filename="..\\..\\secret/../final.pdf")
    assert response.json()["deliverables"][0]["filename"] == "final.pdf"


def test_participants_download_through_short_lived_links(client, db):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    deliverable_id = deliver(client, contract.id).json()["deliverables"][0]["id"]
    url = f"{CONTRACTS}/{contract.id}/deliverables/{deliverable_id}/download-url"

    login(client, POSTER)
    link = client.get(url)
    assert link.status_code == 200
    download = client.get(link.json()["url"])
    assert download.status_code == 200
    assert download.content == FILE
    assert download.headers["content-type"] == "application/octet-stream"
    assert download.headers["x-content-type-options"] == "nosniff"
    assert "attachment" in download.headers["content-disposition"]
    assert "report.pdf" in download.headers["content-disposition"]
    # The file name is part of what is signed.
    assert client.get(link.json()["url"].replace("report.pdf", "x.html")).status_code == 403

    make_student(db, "stranger@thapar.edu", "102100009")
    login(client, "stranger@thapar.edu")
    assert client.get(url).status_code == 404


def test_deliverables_are_append_only(client, db):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    deliver(client, contract.id)
    deliverable = db.scalar(select(Deliverable))
    deliverable.sha256 = "b" * 64
    with pytest.raises(DBAPIError, match="append-only"):
        db.commit()
    db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("DELETE FROM deliverables"))
    db.rollback()


# --- revisions (transitions 3 and 4) -----------------------------------------


def test_revision_round_trip_and_limit(client, db):
    contract, _, _ = awarded(client, db)
    revision_url = f"{CONTRACTS}/{contract.id}/revision"
    login(client, WORKER)
    deliver(client, contract.id)
    assert error_code(client.post(revision_url)) == "not_contract_poster"

    for round_number in range(1, settings.max_revisions + 1):
        login(client, POSTER)
        revised = client.post(revision_url)
        assert revised.status_code == 200, revised.text
        assert revised.json()["status"] == "REVISION"
        assert revised.json()["revisions_used"] == round_number
        assert revised.json()["confirmation_deadline"] is None
        login(client, WORKER)
        again = deliver(client, contract.id, content=FILE + bytes([round_number]))
        assert again.json()["status"] == "DELIVERED"
        assert len(again.json()["deliverables"]) == round_number + 1

    login(client, POSTER)
    limit = client.post(revision_url)
    assert limit.status_code == 409
    assert error_code(limit) == "revision_limit_reached"
    assert (
        client.get(f"{CONTRACTS}/{contract.id}").json()["max_revisions"] == settings.max_revisions
    )


def test_revision_needs_delivered_work(client, db):
    contract, _, _ = awarded(client, db)
    assert client.post(f"{CONTRACTS}/{contract.id}/revision").status_code == 409


# --- disputes (transition 7) ---------------------------------------------------


def test_either_party_can_dispute_delivered_work_and_funds_stay_held(client, db):
    contract, poster, _ = awarded(client, db)
    dispute_url = f"{CONTRACTS}/{contract.id}/dispute"
    reason = {"reason": "The report is missing the required analysis section."}
    assert client.post(dispute_url, json=reason).status_code == 409  # nothing delivered yet

    login(client, WORKER)
    deliver(client, contract.id)
    assert client.post(dispute_url, json={"reason": "too short"}).status_code == 422
    raised = client.post(dispute_url, json=reason)
    assert raised.status_code == 200, raised.text
    body = raised.json()
    assert body["status"] == "DISPUTED"
    assert body["dispute"]["reason"] == reason["reason"]
    assert body["dispute"]["raised_by"]["roll_no"] == "102100002"
    assert body["dispute"]["outcome"] is None
    assert body["escrow_held_paise"] == AMOUNT
    assert balances(db, poster)["held_paise"] == AMOUNT

    login(client, POSTER)
    assert client.post(dispute_url, json=reason).status_code == 409
    assert client.post(f"{CONTRACTS}/{contract.id}/confirm").status_code == 409


# --- the sweeper (transitions 6 and 8) ------------------------------------------


def test_sweeper_releases_when_the_confirmation_window_closes(client, db):
    contract, _, worker = awarded(client, db)
    login(client, WORKER)
    deliver(client, contract.id)
    db.expire_all()
    deadline = db.get(Contract, contract.id).confirmation_deadline

    with SessionLocal() as session:
        early = sweeper_service.sweep(session, deadline - timedelta(seconds=1))
    assert early == {"released": 0, "disputed": 0}
    assert status_of(db, contract) is ContractStatus.DELIVERED

    with SessionLocal() as session:
        assert sweeper_service.sweep(session, deadline)["released"] == 1
    assert status_of(db, contract) is ContractStatus.RELEASED
    assert balances(db, worker)["available_paise"] == AMOUNT
    last = db.scalars(
        select(ContractStatusHistory).order_by(ContractStatusHistory.created_at.desc())
    ).first()
    assert last.new_status is ContractStatus.RELEASED
    assert last.actor_id is None
    assert db.get(Application, contract.application_id).status is ApplicationStatus.COMPLETED

    history = client.get(f"{CONTRACTS}/{contract.id}").json()["history"]
    assert history[-1]["actor"] is None

    with SessionLocal() as session:
        assert sweeper_service.sweep(session, deadline + timedelta(days=1))["released"] == 0


def test_sweeper_disputes_a_missed_delivery_deadline(client, db):
    contract, poster, _ = awarded(client, db)
    with SessionLocal() as session:
        assert sweeper_service.sweep(session, contract.deadline - timedelta(minutes=1)) == {
            "released": 0,
            "disputed": 0,
        }
        assert sweeper_service.sweep(session, contract.deadline)["disputed"] == 1

    assert status_of(db, contract) is ContractStatus.DISPUTED
    dispute = db.scalar(select(Dispute))
    assert dispute.raised_by_id is None
    assert dispute.reason == sweeper_service.MISSED_DEADLINE_REASON
    assert balances(db, poster)["held_paise"] == AMOUNT

    detail = client.get(f"{CONTRACTS}/{contract.id}").json()
    assert detail["dispute"]["raised_by"] is None


def test_confirmation_racing_the_sweeper_settles_exactly_once(client, db):
    contract, poster, worker = awarded(client, db)
    login(client, WORKER)
    deliver(client, contract.id)
    db.expire_all()
    deadline = db.get(Contract, contract.id).confirmation_deadline
    start = Barrier(2)

    def confirm():
        with SessionLocal() as session:
            owner = session.get(User, poster.id)
            start.wait(timeout=10)
            try:
                delivery_service.confirm(session, contract.id, owner)
                session.commit()
                return "confirmed"
            except InvalidStatusTransition:
                session.rollback()
                return "conflict"

    def sweep():
        with SessionLocal() as session:
            start.wait(timeout=10)
            return "swept" if sweeper_service.sweep(session, deadline)["released"] else "skipped"

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = sorted(f.result() for f in [executor.submit(confirm), executor.submit(sweep)])

    assert outcomes in (["confirmed", "skipped"], ["conflict", "swept"])
    assert status_of(db, contract) is ContractStatus.RELEASED
    assert balances(db, worker)["available_paise"] == AMOUNT
    settlements = db.scalar(
        select(func.count())
        .select_from(LedgerTransaction)
        .where(LedgerTransaction.reason == LedgerReason.ESCROW_RELEASE)
    )
    assert settlements == 1


# --- administrator rulings (transitions 9, 10 and 11) -----------------------------


def disputed(client, db) -> tuple[Contract, User, User, str]:
    contract, poster, worker = awarded(client, db)
    login(client, WORKER)
    deliver(client, contract.id)
    client.post(
        f"{CONTRACTS}/{contract.id}/dispute",
        json={"reason": "The poster has not responded to the delivered report."},
    )
    make_student(db, "admin@thapar.edu", "ADMIN-001", admin=True)
    login(client, "admin@thapar.edu")
    dispute_id = client.get(f"{ADMIN}/disputes").json()["items"][0]["id"]
    return contract, poster, worker, dispute_id


def test_admin_endpoints_are_admin_only(client, db):
    contract, _, _ = awarded(client, db)
    for response in (
        client.get(f"{ADMIN}/disputes"),
        client.get(f"{ADMIN}/disputes/{uuid.uuid4()}"),
        client.post(
            f"{ADMIN}/disputes/{uuid.uuid4()}/resolve",
            json={"outcome": "RELEASED", "note": "Ruling for the worker."},
        ),
    ):
        assert response.status_code == 403
        assert error_code(response) == "admin_only"


def test_admin_sees_an_ordered_evidence_timeline_with_hashes(client, db):
    contract, _, _, dispute_id = disputed(client, db)
    queue = client.get(f"{ADMIN}/disputes").json()
    assert queue["total"] == 1
    assert queue["items"][0]["gig_title"] == "Write a project report"
    assert queue["items"][0]["amount_paise"] == AMOUNT

    case = client.get(f"{ADMIN}/disputes/{dispute_id}").json()
    kinds = [event["kind"] for event in case["timeline"]]
    assert kinds == ["STATUS", "DELIVERABLE", "STATUS", "DISPUTE", "STATUS"]
    times = [event["at"] for event in case["timeline"]]
    assert times == sorted(times)
    evidence = case["timeline"][1]["deliverable"]
    assert evidence["sha256"] == hashlib.sha256(FILE).hexdigest()
    downloaded = client.get(evidence["download_url"]).content
    assert hashlib.sha256(downloaded).hexdigest() == evidence["sha256"]
    assert case["contract"]["status"] == "DISPUTED"
    assert case["dispute"]["outcome"] is None


def test_split_ruling_writes_three_entries_and_clears_the_hold(client, db):
    contract, poster, worker, dispute_id = disputed(client, db)
    resolve = f"{ADMIN}/disputes/{dispute_id}/resolve"
    share = AMOUNT * 60 // 100

    for bad in (
        {"outcome": "SPLIT", "note": "Split the amount fairly."},
        {"outcome": "SPLIT", "worker_share_paise": AMOUNT, "note": "Split it all."},
        {"outcome": "SPLIT", "worker_share_paise": 0, "note": "Split nothing."},
    ):
        assert client.post(resolve, json=bad).status_code == 422

    ruled = client.post(
        resolve,
        json={"outcome": "SPLIT", "worker_share_paise": share, "note": "Partial delivery."},
        headers={"Idempotency-Key": "ruling-1"},
    )
    assert ruled.status_code == 200, ruled.text
    assert ruled.json()["contract"]["status"] == "SPLIT"
    assert ruled.json()["dispute"]["outcome"] == "SPLIT"
    assert ruled.json()["timeline"][-1]["kind"] == "RULING"

    split = db.scalar(
        select(LedgerTransaction).where(LedgerTransaction.reason == LedgerReason.ESCROW_SPLIT)
    )
    assert len(split.entries) == 3
    assert balances(db, worker)["available_paise"] == share
    assert balances(db, poster) == {
        "available_paise": 10_000_00 - share,
        "held_paise": 0,
    }
    assert db.get(Application, contract.application_id).status is ApplicationStatus.COMPLETED

    replay = client.post(
        resolve,
        json={"outcome": "SPLIT", "worker_share_paise": share, "note": "Partial delivery."},
        headers={"Idempotency-Key": "ruling-1"},
    )
    assert replay.json() == ruled.json()
    again = client.post(resolve, json={"outcome": "RELEASED", "note": "Change of mind."})
    assert again.status_code == 409


@pytest.mark.parametrize(
    ("outcome", "worker_paid", "application_status"),
    [
        ("RELEASED", AMOUNT, ApplicationStatus.COMPLETED),
        ("REFUNDED", 0, ApplicationStatus.ACCEPTED),
    ],
)
def test_full_rulings(client, db, outcome, worker_paid, application_status):
    contract, poster, worker, dispute_id = disputed(client, db)
    ruled = client.post(
        f"{ADMIN}/disputes/{dispute_id}/resolve",
        json={"outcome": outcome, "note": "Ruling from the evidence timeline."},
    )
    assert ruled.status_code == 200, ruled.text
    assert ruled.json()["contract"]["status"] == outcome
    assert balances(db, worker)["available_paise"] == worker_paid
    assert balances(db, poster)["held_paise"] == 0
    assert db.get(Application, contract.application_id).status is application_status


def test_admin_cannot_rule_on_their_own_contract(client, db):
    contract, poster, _, dispute_id = disputed(client, db)
    poster.role = UserRole.ADMIN
    db.commit()
    login(client, POSTER)
    response = client.post(
        f"{ADMIN}/disputes/{dispute_id}/resolve",
        json={"outcome": "REFUNDED", "note": "Ruling for myself."},
    )
    assert response.status_code == 403
    assert error_code(response) == "admin_is_party"
    assert status_of(db, contract) is ContractStatus.DISPUTED


def test_a_resolved_dispute_cannot_be_edited(client, db):
    _, _, _, dispute_id = disputed(client, db)
    client.post(
        f"{ADMIN}/disputes/{dispute_id}/resolve",
        json={"outcome": "RELEASED", "note": "Ruling for the worker."},
    )
    dispute = db.get(Dispute, uuid.UUID(dispute_id))
    dispute.resolution_note = "Rewritten after the fact."
    with pytest.raises(DBAPIError, match="resolved once"):
        db.commit()
    db.rollback()


def test_signing_is_time_bound():
    from app.services import object_store

    key = f"contracts/{uuid.uuid4().hex}/{uuid.uuid4().hex}"
    expires = int(time.time()) + 60
    good = object_store._signature("GET", key, expires, "")
    object_store.verify("GET", key, expires, good)
    with pytest.raises(InvalidSignature):
        object_store.verify("GET", key, int(time.time()) - 1, good)
