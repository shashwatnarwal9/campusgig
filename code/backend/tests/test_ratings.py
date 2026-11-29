"""Milestone 7: ratings and the derived reputation summary (FR-8.6, FR-8.7)."""

import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.models.contract import Contract
from app.models.rating import Rating
from app.services import rating_service
from tests.test_delivery import ADMIN, POSTER, WORKER, awarded, deliver, login, make_student

CONTRACTS = "/api/v1/contracts"
USERS = "/api/v1/users"


def error_code(response) -> str:
    return response.json()["detail"]["code"]


def released(client, db) -> tuple[Contract, object, object]:
    """A contract the poster confirmed, so escrow paid the worker (settled)."""
    contract, poster, worker = awarded(client, db)
    login(client, WORKER)
    assert deliver(client, contract.id).status_code == 201
    login(client, POSTER)
    assert client.post(f"{CONTRACTS}/{contract.id}/confirm").status_code == 200
    return contract, poster, worker


def rate(client, contract_id, score=5, comment=None):
    body = {"score": score}
    if comment is not None:
        body["comment"] = comment
    return client.post(f"{CONTRACTS}/{contract_id}/ratings", json=body)


# --- FR-8.6: rating -----------------------------------------------------------------


def test_both_parties_rate_each_other_once_settled(client, db):
    contract, poster, worker = released(client, db)

    by_poster = rate(client, contract.id, 5, "Delivered early and clean.")
    assert by_poster.status_code == 201, by_poster.text
    ratings = by_poster.json()["ratings"]
    assert len(ratings) == 1
    assert ratings[0]["rater"]["id"] == str(poster.id)
    assert ratings[0]["ratee"]["id"] == str(worker.id)
    assert ratings[0]["comment"] == "Delivered early and clean."

    login(client, WORKER)
    by_worker = rate(client, contract.id, 4)
    assert by_worker.status_code == 201
    assert len(by_worker.json()["ratings"]) == 2
    assert "email" not in by_worker.json()["ratings"][0]["rater"]


def test_cannot_rate_twice(client, db):
    contract, _, _ = released(client, db)
    assert rate(client, contract.id, 5).status_code == 201
    again = rate(client, contract.id, 1)
    assert again.status_code == 409
    assert error_code(again) == "already_rated"


def test_cannot_rate_an_unsettled_contract(client, db):
    contract, _, _ = awarded(client, db)
    response = rate(client, contract.id, 5)
    assert response.status_code == 409
    assert error_code(response) == "contract_not_settled"


def test_stranger_cannot_rate(client, db):
    contract, _, _ = released(client, db)
    make_student(db, "stranger@thapar.edu", "102100009")
    login(client, "stranger@thapar.edu")
    response = rate(client, contract.id, 1)
    assert response.status_code == 404


def test_score_must_be_one_to_five(client, db):
    contract, _, _ = released(client, db)
    for bad in (0, 6, 3.5, "5", None):
        assert rate(client, contract.id, bad).status_code == 422, bad


def test_blank_comment_is_stored_as_none(client, db):
    contract, _, _ = released(client, db)
    body = rate(client, contract.id, 3, "   ").json()
    assert body["ratings"][0]["comment"] is None


def test_refunded_contract_can_be_rated(client, db):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    deliver(client, contract.id)
    client.post(f"{CONTRACTS}/{contract.id}/dispute", json={"reason": "Scope disagreement here."})
    make_student(db, "admin@thapar.edu", "102100099", admin=True)
    login(client, "admin@thapar.edu")
    dispute_id = client.get(f"{ADMIN}/disputes").json()["items"][0]["id"]
    ruling = client.post(
        f"{ADMIN}/disputes/{dispute_id}/resolve",
        json={"outcome": "REFUNDED", "note": "Work did not match the brief."},
    )
    assert ruling.status_code == 200, ruling.text
    login(client, POSTER)
    assert rate(client, contract.id, 2).status_code == 201


# --- database backstops ---------------------------------------------------------------


def test_database_refuses_ratings_on_unsettled_contracts(client, db):
    contract, poster, worker = awarded(client, db)
    db.add(Rating(contract_id=contract.id, rater_id=poster.id, ratee_id=worker.id, score=5))
    with pytest.raises(DBAPIError, match="not settled"):
        db.commit()
    db.rollback()


def test_database_refuses_a_rating_between_non_parties(client, db):
    contract, poster, _ = released(client, db)
    stranger = make_student(db, "stranger@thapar.edu", "102100009")
    db.add(Rating(contract_id=contract.id, rater_id=poster.id, ratee_id=stranger.id, score=5))
    with pytest.raises(DBAPIError, match="two parties"):
        db.commit()
    db.rollback()


def test_ratings_are_append_only(client, db):
    contract, _, _ = released(client, db)
    rate(client, contract.id, 5)
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("UPDATE ratings SET score = 1"))
    db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("DELETE FROM ratings"))
    db.rollback()
    assert db.scalar(select(func.count()).select_from(Rating)) == 1


# --- FR-8.7: reputation -----------------------------------------------------------


def test_reputation_is_derived_from_settled_contracts(client, db):
    contract, poster, worker = released(client, db)
    rate(client, contract.id, 4, "Good work, slightly late.")
    login(client, WORKER)
    rate(client, contract.id, 5)

    worker_rep = client.get(f"{USERS}/{worker.id}/reputation").json()
    assert worker_rep["ratings_count"] == 1
    assert worker_rep["average_score"] == 4.0
    assert worker_rep["as_worker"] == {"ratings_count": 1, "average_score": 4.0}
    assert worker_rep["as_poster"] == {"ratings_count": 0, "average_score": None}
    assert worker_rep["distribution"]["4"] == 1
    assert worker_rep["settled_as_worker"] == 1
    assert worker_rep["paid_as_worker"] == 1
    assert worker_rep["recent"][0]["comment"] == "Good work, slightly late."
    assert worker_rep["recent"][0]["capacity"] == "worker"
    assert "rater" not in worker_rep["recent"][0]

    poster_rep = client.get(f"{USERS}/{poster.id}/reputation").json()
    assert poster_rep["as_poster"] == {"ratings_count": 1, "average_score": 5.0}
    assert poster_rep["settled_as_poster"] == 1


def test_reputation_for_a_new_student_is_empty(client, db):
    student = make_student(db, "new@thapar.edu", "102100010")
    login(client, "new@thapar.edu")
    body = client.get(f"{USERS}/{student.id}/reputation").json()
    assert body["ratings_count"] == 0
    assert body["average_score"] is None
    assert body["recent"] == []


def test_reputation_needs_a_session_and_a_real_user(client, db):
    student = make_student(db, "new@thapar.edu", "102100010")
    assert client.get(f"{USERS}/{student.id}/reputation").status_code == 401
    login(client, "new@thapar.edu")
    assert client.get(f"{USERS}/{uuid.uuid4()}/reputation").status_code == 404


def test_reputation_recomputes_to_the_same_answer(client, db):
    """Nothing is cached: two computations from the same rows always agree."""
    contract, _, worker = released(client, db)
    rate(client, contract.id, 3)
    first = rating_service.summaries(db, [worker.id])[worker.id]
    second = rating_service.summaries(db, [worker.id])[worker.id]
    assert first.average_score == second.average_score == 3.0
    assert first.distribution == second.distribution


def test_applicant_list_carries_reputation(client, db):
    contract, poster, worker = released(client, db)
    rate(client, contract.id, 5)

    # The worker applies to a second gig by the same poster.
    login(client, POSTER)
    gig = client.post(
        "/api/v1/gigs",
        json={
            "title": "Another report to write",
            "description": "A short brief that is comfortably past the minimum length for a gig.",
            "category": "WRITING",
            "budget": "1000.00",
            "deadline": "2099-01-01T00:00:00Z",
        },
    ).json()
    login(client, WORKER)
    client.post(f"/api/v1/gigs/{gig['id']}/apply", json={})
    login(client, POSTER)
    applicants = client.get(f"/api/v1/gigs/{gig['id']}/applications").json()
    assert applicants[0]["reputation"]["average_score"] == 5.0
    assert applicants[0]["reputation"]["settled_as_worker"] == 1
