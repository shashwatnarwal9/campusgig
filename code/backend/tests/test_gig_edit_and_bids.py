"""Completing Milestones 2 and 3: gig editing and withdrawal (FR-3.7), application
withdrawal (FR-4.8), and priced bids with counter-offers (FR-4.9)."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.security import hash_password
from app.models.application import Application, ApplicationStatus
from app.models.contract import Contract
from app.models.gig import Gig, GigState
from app.models.ledger import LedgerReason, LedgerTransaction
from app.models.user import User
from app.services import ledger_service

GIGS = "/api/v1/gigs"
APPLICATIONS = "/api/v1/applications"
PASSWORD = "CampusGig123"
POSTER = "poster@thapar.edu"
WORKER = "worker@thapar.edu"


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


def login(client, email: str) -> None:
    client.post("/api/v1/auth/logout")
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text


def gig_payload(**overrides) -> dict:
    payload = {
        "title": "Design a fest poster",
        "description": "A short brief that is comfortably past the minimum length for a gig.",
        "category": "DESIGN",
        "budget": "2000.00",
        "deadline": (datetime.now(UTC) + timedelta(days=7)).isoformat(),
        "duration_days": 2,
    }
    payload.update(overrides)
    return payload


def setup_gig(client, db) -> tuple[dict, User, User]:
    """Poster posts a gig; the client ends logged in as the poster."""
    poster = make_student(db, POSTER, "102100001")
    worker = make_student(db, WORKER, "102100002")
    login(client, POSTER)
    gig = client.post(GIGS, json=gig_payload())
    assert gig.status_code == 201, gig.text
    return gig.json(), poster, worker


def apply(client, gig_id: str, **body):
    login(client, WORKER)
    return client.post(f"{GIGS}/{gig_id}/apply", json={"message": "I can do it.", **body})


def fund(client, amount_paise: int = 10_000_00) -> None:
    response = client.post(
        "/api/v1/wallet/deposits",
        json={"amount_paise": amount_paise},
        headers={"Idempotency-Key": f"fund-{uuid.uuid4()}"},
    )
    assert response.status_code == 201, response.text


# --- FR-3.7: editing ----------------------------------------------------------


def test_poster_edits_an_open_gig(client, db):
    gig, _, _ = setup_gig(client, db)
    response = client.patch(
        f"{GIGS}/{gig['id']}", json={"title": "Design two fest posters", "budget": "3500.00"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["title"] == "Design two fest posters"
    assert body["budget"] == "3500.00"
    assert body["category"] == "DESIGN"  # untouched fields stay as they were


def test_edit_can_clear_duration_but_not_required_fields(client, db):
    gig, _, _ = setup_gig(client, db)
    cleared = client.patch(f"{GIGS}/{gig['id']}", json={"duration_days": None})
    assert cleared.status_code == 200
    assert cleared.json()["duration_days"] is None

    refused = client.patch(f"{GIGS}/{gig['id']}", json={"title": None})
    assert refused.status_code == 422
    empty = client.patch(f"{GIGS}/{gig['id']}", json={})
    assert empty.status_code == 422


def test_edit_validates_like_creation(client, db):
    gig, _, _ = setup_gig(client, db)
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    assert client.patch(f"{GIGS}/{gig['id']}", json={"deadline": past}).status_code == 422
    assert client.patch(f"{GIGS}/{gig['id']}", json={"budget": "0"}).status_code == 422
    assert client.patch(f"{GIGS}/{gig['id']}", json={"title": "abc"}).status_code == 422


def test_edit_cannot_change_poster_or_state(client, db):
    gig, poster, worker = setup_gig(client, db)
    response = client.patch(
        f"{GIGS}/{gig['id']}",
        json={"title": "Still my gig here", "poster_id": str(worker.id), "state": "CLOSED"},
    )
    assert response.status_code == 200
    db.expire_all()
    stored = db.get(Gig, uuid.UUID(gig["id"]))
    assert stored.poster_id == poster.id
    assert stored.state is GigState.OPEN


def test_only_the_poster_can_edit_or_withdraw(client, db):
    gig, _, _ = setup_gig(client, db)
    login(client, WORKER)
    edit = client.patch(f"{GIGS}/{gig['id']}", json={"title": "Hijacked gig title"})
    assert edit.status_code == 403
    assert error_code(edit) == "not_gig_owner"
    withdraw = client.post(f"{GIGS}/{gig['id']}/withdraw")
    assert withdraw.status_code == 403


def test_awarded_gig_cannot_be_edited_or_withdrawn(client, db):
    gig, _, _ = setup_gig(client, db)
    fund(client)
    application = apply(client, gig["id"]).json()
    login(client, POSTER)
    accepted = client.patch(f"{APPLICATIONS}/{application['id']}", json={"status": "ACCEPTED"})
    assert accepted.status_code == 200, accepted.text

    edit = client.patch(f"{GIGS}/{gig['id']}", json={"title": "Changed after award"})
    assert edit.status_code == 409
    assert error_code(edit) == "gig_not_editable"
    assert client.post(f"{GIGS}/{gig['id']}/withdraw").status_code == 409


# --- FR-3.7: withdrawal -------------------------------------------------------


def test_withdrawing_a_gig_hides_it_and_declines_applicants(client, db):
    gig, _, _ = setup_gig(client, db)
    application = apply(client, gig["id"]).json()
    login(client, POSTER)

    response = client.post(f"{GIGS}/{gig['id']}/withdraw")
    assert response.status_code == 200
    assert response.json()["state"] == "WITHDRAWN"

    assert client.get(GIGS).json()["total"] == 0
    # Still visible to its poster, in My Gigs and by id.
    assert client.get(f"{GIGS}/{gig['id']}").status_code == 200
    assert client.get(f"{GIGS}/mine").json()["items"][0]["state"] == "WITHDRAWN"

    db.expire_all()
    stored = db.get(Application, uuid.UUID(application["id"]))
    assert stored.status is ApplicationStatus.REJECTED

    login(client, WORKER)
    assert client.get(f"{GIGS}/{gig['id']}").status_code == 404
    late = client.post(f"{GIGS}/{gig['id']}/apply", json={})
    assert late.status_code == 409
    assert error_code(late) == "gig_not_open"


def test_cannot_apply_to_a_withdrawn_gig(client, db):
    gig, _, _ = setup_gig(client, db)
    client.post(f"{GIGS}/{gig['id']}/withdraw")
    response = apply(client, gig["id"])
    assert response.status_code == 409
    assert error_code(response) == "gig_not_open"


# --- FR-4.8: application withdrawal ----------------------------------------------


def test_applicant_withdraws_a_pending_application(client, db):
    gig, _, _ = setup_gig(client, db)
    application = apply(client, gig["id"]).json()
    response = client.post(f"{APPLICATIONS}/{application['id']}/withdraw")
    assert response.status_code == 200
    assert response.json()["status"] == "WITHDRAWN"

    mine = client.get(f"{APPLICATIONS}/me").json()
    assert mine["summary"]["withdrawn"] == 1
    assert mine["summary"]["applied"] == 0

    # The poster can no longer accept it.
    login(client, POSTER)
    accept = client.patch(f"{APPLICATIONS}/{application['id']}", json={"status": "ACCEPTED"})
    assert accept.status_code == 409


def test_only_the_applicant_can_withdraw(client, db):
    gig, _, _ = setup_gig(client, db)
    application = apply(client, gig["id"]).json()
    login(client, POSTER)
    response = client.post(f"{APPLICATIONS}/{application['id']}/withdraw")
    assert response.status_code == 403
    assert error_code(response) == "not_applicant"


def test_poster_cannot_set_withdrawn_through_a_decision(client, db):
    gig, _, _ = setup_gig(client, db)
    application = apply(client, gig["id"]).json()
    login(client, POSTER)
    response = client.patch(f"{APPLICATIONS}/{application['id']}", json={"status": "WITHDRAWN"})
    assert response.status_code == 409


def test_accepted_application_cannot_be_withdrawn(client, db):
    gig, _, _ = setup_gig(client, db)
    fund(client)
    application = apply(client, gig["id"]).json()
    login(client, POSTER)
    client.patch(f"{APPLICATIONS}/{application['id']}", json={"status": "ACCEPTED"})
    login(client, WORKER)
    response = client.post(f"{APPLICATIONS}/{application['id']}/withdraw")
    assert response.status_code == 409
    assert error_code(response) == "invalid_status_transition"


def test_withdraw_unknown_application_is_404(client, db):
    setup_gig(client, db)
    response = client.post(f"{APPLICATIONS}/{uuid.uuid4()}/withdraw")
    assert response.status_code == 404


# --- FR-4.9: priced bids and counter-offers ---------------------------------------


def test_apply_without_a_bid_offers_the_budget(client, db):
    gig, _, _ = setup_gig(client, db)
    body = apply(client, gig["id"]).json()
    assert body["bid_paise"] is None
    assert body["offer_paise"] == 2000_00


def test_apply_with_a_bid(client, db):
    gig, _, _ = setup_gig(client, db)
    body = apply(client, gig["id"], bid_paise=1750_00).json()
    assert body["bid_paise"] == 1750_00
    assert body["offer_paise"] == 1750_00


def test_bid_must_be_whole_positive_paise(client, db):
    gig, _, _ = setup_gig(client, db)
    for bad in (0, -5, 12.5, "100", 10**12):
        response = apply(client, gig["id"], bid_paise=bad)
        assert response.status_code == 422, bad


def test_award_escrows_the_bid_not_the_budget(client, db):
    gig, poster, _ = setup_gig(client, db)
    fund(client)
    application = apply(client, gig["id"], bid_paise=1500_00).json()
    login(client, POSTER)
    accepted = client.patch(f"{APPLICATIONS}/{application['id']}", json={"status": "ACCEPTED"})
    assert accepted.status_code == 200, accepted.text

    db.expire_all()
    contract = db.scalar(select(Contract))
    assert contract.amount_paise == 1500_00
    assert ledger_service.balances(db, poster) == {
        "available_paise": 10_000_00 - 1500_00,
        "held_paise": 1500_00,
    }


def test_counter_offer_then_accept_changes_the_price(client, db):
    gig, poster, _ = setup_gig(client, db)
    fund(client)
    application = apply(client, gig["id"], bid_paise=2500_00).json()

    login(client, POSTER)
    countered = client.post(
        f"{APPLICATIONS}/{application['id']}/counter", json={"amount_paise": 2200_00}
    )
    assert countered.status_code == 200, countered.text
    assert countered.json()["counter_paise"] == 2200_00
    # Until the applicant agrees, an award would still pay their own price.
    assert countered.json()["offer_paise"] == 2500_00

    login(client, WORKER)
    agreed = client.post(f"{APPLICATIONS}/{application['id']}/accept-counter")
    assert agreed.status_code == 200, agreed.text
    assert agreed.json()["bid_paise"] == 2200_00
    assert agreed.json()["counter_paise"] is None

    login(client, POSTER)
    client.patch(f"{APPLICATIONS}/{application['id']}", json={"status": "ACCEPTED"})
    db.expire_all()
    hold = db.scalar(
        select(LedgerTransaction).where(LedgerTransaction.reason == LedgerReason.ESCROW_HOLD)
    )
    assert hold is not None
    assert db.scalar(select(Contract)).amount_paise == 2200_00


def test_only_the_poster_counters_and_only_the_applicant_accepts(client, db):
    gig, _, _ = setup_gig(client, db)
    application = apply(client, gig["id"]).json()

    own_counter = client.post(
        f"{APPLICATIONS}/{application['id']}/counter", json={"amount_paise": 100_00}
    )
    assert own_counter.status_code == 403
    assert error_code(own_counter) == "not_gig_owner"

    login(client, POSTER)
    client.post(f"{APPLICATIONS}/{application['id']}/counter", json={"amount_paise": 1800_00})
    poster_accepts = client.post(f"{APPLICATIONS}/{application['id']}/accept-counter")
    assert poster_accepts.status_code == 403
    assert error_code(poster_accepts) == "not_applicant"


def test_accept_counter_without_one_is_a_conflict(client, db):
    gig, _, _ = setup_gig(client, db)
    application = apply(client, gig["id"]).json()
    response = client.post(f"{APPLICATIONS}/{application['id']}/accept-counter")
    assert response.status_code == 409
    assert error_code(response) == "no_counter_offer"


def test_no_counter_offer_on_a_decided_application(client, db):
    gig, _, _ = setup_gig(client, db)
    application = apply(client, gig["id"]).json()
    login(client, POSTER)
    client.patch(f"{APPLICATIONS}/{application['id']}", json={"status": "REJECTED"})
    response = client.post(
        f"{APPLICATIONS}/{application['id']}/counter", json={"amount_paise": 1800_00}
    )
    assert response.status_code == 409


def test_applicant_list_shows_bids(client, db):
    gig, _, _ = setup_gig(client, db)
    apply(client, gig["id"], bid_paise=1900_00)
    login(client, POSTER)
    applicants = client.get(f"{GIGS}/{gig['id']}/applications").json()
    assert applicants[0]["bid_paise"] == 1900_00
    assert applicants[0]["offer_paise"] == 1900_00
    assert "email" not in applicants[0]["applicant"]


def test_editing_the_budget_moves_unpriced_offers_only(client, db):
    gig, _, _ = setup_gig(client, db)
    unpriced = apply(client, gig["id"]).json()
    other = make_student(db, "third@thapar.edu", "102100003")
    client.post("/api/v1/auth/logout")
    client.post("/api/v1/auth/login", json={"email": other.email, "password": PASSWORD})
    priced = client.post(f"{GIGS}/{gig['id']}/apply", json={"bid_paise": 1000_00}).json()

    login(client, POSTER)
    client.patch(f"{GIGS}/{gig['id']}", json={"budget": "3000.00"})
    applicants = {a["id"]: a for a in client.get(f"{GIGS}/{gig['id']}/applications").json()}
    assert applicants[unpriced["id"]]["offer_paise"] == 3000_00
    assert applicants[priced["id"]]["offer_paise"] == 1000_00
