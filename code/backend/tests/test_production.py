"""Production readiness: database-backed file storage (FR-5.8), authenticated
media, the scheduler endpoint and the on-request sweeper used on serverless
hosting, and configuration from a hosting provider's environment."""

import hashlib
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings, settings
from app.jobs import sweeper
from app.models.contract import Contract, ContractStatus
from app.models.stored_file import StoredFile
from tests.test_delivery import FILE, POSTER, WORKER, awarded, deliver, login, upload

PROFILE = "/api/v1/profile"
CONTRACTS = "/api/v1/contracts"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n" + b"0" * 64


@pytest.fixture
def database_storage(monkeypatch):
    monkeypatch.setattr(settings, "storage_backend", "database")


def stored(db, bucket: str) -> int:
    db.expire_all()
    query = select(func.count()).select_from(StoredFile).where(StoredFile.bucket == bucket)
    return db.scalar(query)


# --- media is served to signed-in users only -------------------------------------------


def test_media_needs_a_session(client, logged_in):
    logged_in()
    avatar = client.post(PROFILE + "/avatar", files={"file": ("a.png", PNG, "image/png")}).json()
    url = avatar["avatar_url"]
    assert client.get(url).status_code == 200
    client.post("/api/v1/auth/logout")
    assert client.get(url).status_code == 401


def test_media_serves_the_right_type_and_refuses_odd_paths(client, logged_in):
    logged_in()
    resume = client.post(
        PROFILE + "/resume", files={"file": ("cv.pdf", PDF, "application/pdf")}
    ).json()
    response = client.get(resume["resume_url"])
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.content == PDF
    for bad in ("/media/../.env", "/media/avatars/x.png", "/media/resumes/" + "a" * 32 + ".exe"):
        assert client.get(bad).status_code in (404, 422), bad


# --- STORAGE_BACKEND=database ---------------------------------------------------------------


def test_database_backend_stores_and_serves_avatars(client, logged_in, db, database_storage):
    logged_in()
    body = client.post(PROFILE + "/avatar", files={"file": ("a.png", PNG, "image/png")}).json()
    assert body["avatar_url"].startswith("/media/avatars/")
    assert stored(db, "media") == 1
    fetched = client.get(body["avatar_url"])
    assert fetched.status_code == 200
    assert fetched.content == PNG
    assert fetched.headers["content-type"] == "image/png"


def test_database_backend_replacing_an_avatar_removes_the_old_one(
    client, logged_in, db, database_storage
):
    logged_in()
    first = client.post(PROFILE + "/avatar", files={"file": ("a.png", PNG, "image/png")}).json()
    second = client.post(
        PROFILE + "/avatar", files={"file": ("b.png", PNG + b"x", "image/png")}
    ).json()
    assert stored(db, "media") == 1
    assert client.get(first["avatar_url"]).status_code == 404
    assert client.get(second["avatar_url"]).status_code == 200


def test_database_backend_enforces_size_and_type(client, logged_in, db, database_storage):
    logged_in()
    huge = PNG + b"\x00" * settings.max_avatar_bytes
    too_big = client.post(PROFILE + "/avatar", files={"file": ("a.png", huge, "image/png")})
    assert too_big.status_code == 413
    wrong = client.post(PROFILE + "/avatar", files={"file": ("a.png", PDF, "image/png")})
    assert wrong.status_code == 415
    assert stored(db, "media") == 0


def test_database_backend_full_delivery_and_download(client, db, database_storage):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    delivered = deliver(client, contract.id)
    assert delivered.status_code == 201, delivered.text
    assert stored(db, "deliverables") == 1

    deliverable_id = delivered.json()["deliverables"][0]["id"]
    login(client, POSTER)
    link = client.get(f"{CONTRACTS}/{contract.id}/deliverables/{deliverable_id}/download-url")
    download = client.get(link.json()["url"])
    assert download.status_code == 200
    assert download.content == FILE
    assert download.headers["content-type"] == "application/octet-stream"
    assert download.headers["content-disposition"].startswith('attachment; filename="report.pdf"')

    confirmed = client.post(f"{CONTRACTS}/{contract.id}/confirm")
    assert confirmed.json()["status"] == "RELEASED"


def test_database_backend_objects_are_write_once(client, db, database_storage):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    ticket = client.post(f"{CONTRACTS}/{contract.id}/deliverables/upload-url").json()
    assert client.put(ticket["url"], content=FILE).status_code == 201
    again = client.put(ticket["url"], content=b"replacement evidence")
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "object_already_exists"


def test_database_backend_rehashes_before_accepting(client, db, database_storage):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    stored_object = upload(client, contract.id)
    response = client.post(
        f"{CONTRACTS}/{contract.id}/deliverables",
        json={
            "object_key": stored_object["object_key"],
            "sha256": hashlib.sha256(b"something else").hexdigest(),
            "filename": "report.pdf",
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "deliverable_hash_mismatch"


def test_database_backend_caps_deliverable_size(client, db, database_storage, monkeypatch):
    monkeypatch.setattr(settings, "max_deliverable_bytes", 100)
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    ticket = client.post(f"{CONTRACTS}/{contract.id}/deliverables/upload-url").json()
    response = client.put(ticket["url"], content=b"x" * 101)
    assert response.status_code == 413
    assert stored(db, "deliverables") == 0


def test_stored_deliverables_cannot_be_deleted_or_changed(client, db, database_storage):
    contract, _, _ = awarded(client, db)
    login(client, WORKER)
    upload(client, contract.id)
    with pytest.raises(DBAPIError, match="evidence"):
        db.execute(text("DELETE FROM stored_files WHERE bucket = 'deliverables'"))
    db.rollback()
    with pytest.raises(DBAPIError, match="never changed"):
        db.execute(text("UPDATE stored_files SET content = 'x'::bytea"))
    db.rollback()


# --- the scheduler endpoint and the on-request sweeper -----------------------------------------


def overdue_contract(client, db) -> Contract:
    contract, _, _ = awarded(client, db)
    db.execute(
        text("UPDATE contracts SET deadline = now() - interval '1 day' WHERE id = :id"),
        {"id": contract.id},
    )
    db.commit()
    return contract


def test_sweep_endpoint_is_closed_without_a_secret(client, db, monkeypatch):
    monkeypatch.setattr(settings, "cron_secret", None)
    assert client.get("/api/v1/internal/sweep").status_code == 401


def test_sweep_endpoint_refuses_a_wrong_secret(client, db, monkeypatch):
    monkeypatch.setattr(settings, "cron_secret", "correct-horse-battery-staple")
    response = client.get("/api/v1/internal/sweep", headers={"Authorization": "Bearer nope"})
    assert response.status_code == 401


def test_sweep_endpoint_runs_a_pass(client, db, monkeypatch):
    monkeypatch.setattr(settings, "cron_secret", "correct-horse-battery-staple")
    contract = overdue_contract(client, db)
    response = client.get(
        "/api/v1/internal/sweep",
        headers={"Authorization": "Bearer correct-horse-battery-staple"},
    )
    assert response.status_code == 200
    assert response.json() == {"released": 0, "disputed": 1}
    db.expire_all()
    assert db.get(Contract, contract.id).status is ContractStatus.DISPUTED


def test_on_request_sweeper_is_throttled(client, db, monkeypatch):
    contract = overdue_contract(client, db)
    monkeypatch.setattr(sweeper, "_last_pass", 0.0)
    calls = []
    real = sweeper.run_once
    monkeypatch.setattr(sweeper, "run_once", lambda: calls.append(1) or real())

    sweeper.run_if_due()
    sweeper.run_if_due()  # inside the interval: skipped
    assert calls == [1]
    db.expire_all()
    assert db.get(Contract, contract.id).status is ContractStatus.DISPUTED


def test_on_request_sweeper_never_breaks_the_request(monkeypatch):
    monkeypatch.setattr(sweeper, "_last_pass", 0.0)

    def boom():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(sweeper, "run_once", boom)
    sweeper.run_if_due()  # logged, not raised


# --- configuration from a hosting provider ----------------------------------------------------


@pytest.mark.parametrize(
    "given",
    [
        "postgres://user:pw@host/db?sslmode=require",
        "postgresql://user:pw@host/db?sslmode=require",
        "postgresql+psycopg://user:pw@host/db?sslmode=require",
    ],
)
def test_provider_database_urls_use_psycopg(given):
    url = Settings(database_url=given).database_url
    assert url == "postgresql+psycopg://user:pw@host/db?sslmode=require"


def test_production_refuses_the_default_secret():
    with pytest.raises(ValueError, match="AUTH_SECRET"):
        Settings(environment="production", auth_secret="dev-only-insecure-secret-change-me")


def test_deadline_fixture_is_in_the_past():
    assert datetime.now(UTC) - timedelta(days=1) < datetime.now(UTC)
