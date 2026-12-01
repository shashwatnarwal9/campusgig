"""Real top-ups through Razorpay: a paid order is credited exactly once, for the
amount Razorpay says was paid, to the user the order was opened for."""

import hashlib
import hmac
import json

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.models.ledger import LedgerTransaction
from app.models.user import User
from app.services import ledger_service, payment_service

WALLET = "/api/v1/wallet"
SECRET = "whsec-test"


@pytest.fixture
def gateway(monkeypatch):
    """A fake Razorpay: orders live in a dict, keyed by id."""
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_key")
    monkeypatch.setattr(settings, "razorpay_key_secret", "secret")
    monkeypatch.setattr(settings, "razorpay_webhook_secret", SECRET)
    orders: dict[str, dict] = {}

    def fake_call(method, path, body=None):
        if method == "POST":
            order_id = f"order_T{len(orders)}"
            orders[order_id] = {
                "id": order_id,
                "amount": body["amount"],
                "amount_paid": 0,
                "status": "created",
                "notes": body["notes"],
            }
            return orders[order_id]
        return orders[path.rsplit("/", 1)[1]]

    monkeypatch.setattr(payment_service, "_call", fake_call)
    return orders


def pay(orders, order_id):
    orders[order_id].update(status="paid", amount_paid=orders[order_id]["amount"])


def webhook(client, order, secret=SECRET):
    body = json.dumps({"event": "order.paid", "payload": {"order": {"entity": order}}}).encode()
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        f"{WALLET}/payments/webhook", content=body, headers={"X-Razorpay-Signature": signature}
    )


def available(db, email):
    db.expire_all()
    user = db.scalar(select(User).where(User.email == email))
    return ledger_service.balances(db, user)["available_paise"]


def test_paid_order_is_credited_once_by_browser_and_webhook(client, logged_in, db, gateway):
    me = logged_in()
    assert client.get(WALLET).json()["razorpay_key_id"] == "rzp_test_key"
    order_id = client.post(f"{WALLET}/payments/orders", json={"amount_paise": 500_00}).json()[
        "order_id"
    ]

    # Not paid yet: nothing credited.
    confirm = client.post(f"{WALLET}/payments/confirm", json={"order_id": order_id})
    assert confirm.json() == {"credited": False}
    assert available(db, me["email"]) == 0

    pay(gateway, order_id)
    assert client.post(f"{WALLET}/payments/confirm", json={"order_id": order_id}).json() == {
        "credited": True
    }
    assert webhook(client, gateway[order_id]).status_code == 200
    assert client.post(f"{WALLET}/payments/confirm", json={"order_id": order_id}).status_code == 200

    assert available(db, me["email"]) == 500_00
    assert db.scalar(select(func.count()).select_from(LedgerTransaction)) == 1


def test_webhook_alone_credits_a_closed_tab(client, logged_in, db, gateway):
    me = logged_in()
    order_id = client.post(f"{WALLET}/payments/orders", json={"amount_paise": 250_00}).json()[
        "order_id"
    ]
    pay(gateway, order_id)
    assert webhook(client, gateway[order_id]).status_code == 200
    assert available(db, me["email"]) == 250_00


def test_forged_webhook_is_refused(client, logged_in, db, gateway):
    me = logged_in()
    order_id = client.post(f"{WALLET}/payments/orders", json={"amount_paise": 250_00}).json()[
        "order_id"
    ]
    pay(gateway, order_id)
    assert webhook(client, gateway[order_id], secret="guess").status_code == 403
    assert available(db, me["email"]) == 0


def test_cannot_confirm_someone_elses_order(client, logged_in, db, gateway):
    logged_in()
    order_id = client.post(f"{WALLET}/payments/orders", json={"amount_paise": 250_00}).json()[
        "order_id"
    ]
    pay(gateway, order_id)
    client.post("/api/v1/auth/logout")
    logged_in(email="other@thapar.edu", roll_no="102103998")
    response = client.post(f"{WALLET}/payments/confirm", json={"order_id": order_id})
    assert response.status_code == 404
    assert available(db, "other@thapar.edu") == 0


def test_simulated_top_up_is_off_when_the_gateway_is_on(client, logged_in, gateway):
    logged_in()
    response = client.post(
        f"{WALLET}/deposits", json={"amount_paise": 100_00}, headers={"Idempotency-Key": "k"}
    )
    assert response.status_code == 409


@pytest.mark.parametrize("order_id", ["../payments", "order_1/../x", "pay_123"])
def test_order_id_shape_is_checked(client, logged_in, gateway, order_id):
    logged_in()
    response = client.post(f"{WALLET}/payments/confirm", json={"order_id": order_id})
    assert response.status_code == 422
