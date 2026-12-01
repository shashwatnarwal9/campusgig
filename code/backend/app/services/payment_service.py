"""Real top-ups through Razorpay (UPI QR in Razorpay Checkout).

1. `create_order` opens a Razorpay order for the amount, tagged with the user.
2. The payer scans the UPI QR (or picks a UPI app) in Checkout and pays.
3. `credit_order` posts the DEPOSIT once the order is paid. Both the browser
   (`confirm`) and Razorpay's webhook call it; the unique `external_ref` on the
   ledger transaction makes the second report a no-op.

The amount and owner always come from Razorpay's copy of the order, never from
the browser, so a client cannot credit itself more than it paid.
"""

import base64
import hashlib
import hmac
import json
import logging
import urllib.error
import urllib.request
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import PaymentGatewayError, PaymentNotFound
from app.models.ledger import LedgerTransaction
from app.models.user import User
from app.services import ledger_service

API = "https://api.razorpay.com/v1"
log = logging.getLogger(__name__)


def enabled() -> bool:
    return bool(settings.razorpay_key_id and settings.razorpay_key_secret)


def _call(method: str, path: str, body: dict | None = None) -> dict[str, Any]:
    token = base64.b64encode(
        f"{settings.razorpay_key_id}:{settings.razorpay_key_secret}".encode()
    ).decode()
    request = urllib.request.Request(
        API + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Basic {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code in (400, 404):
            raise PaymentNotFound() from error
        log.error("Razorpay %s %s failed: %s", method, path, error.read()[:500])
        raise PaymentGatewayError() from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise PaymentGatewayError() from error


def create_order(user: User, amount_paise: int) -> dict[str, Any]:
    order = _call(
        "POST",
        "/orders",
        {"amount": amount_paise, "currency": "INR", "notes": {"user_id": str(user.id)}},
    )
    return {
        "key_id": settings.razorpay_key_id,
        "order_id": order["id"],
        "amount_paise": order["amount"],
    }


def confirm(db: Session, user: User, order_id: str) -> bool:
    """Browser callback after Checkout succeeds. True once the order is credited."""
    order = _call("GET", f"/orders/{order_id}")
    if order.get("notes", {}).get("user_id") != str(user.id):
        raise PaymentNotFound()
    return credit_order(db, order)


def credit_order(db: Session, order: dict[str, Any]) -> bool:
    """Post the DEPOSIT for a paid Razorpay order, once. Commits.
    Returns False while the order is unpaid."""
    if order.get("status") != "paid":
        return False
    order_id = order["id"]
    if db.scalar(select(LedgerTransaction.id).where(LedgerTransaction.external_ref == order_id)):
        return True
    user = db.get(User, uuid.UUID(order["notes"]["user_id"]))
    if user is None:
        # Paid, but the account is gone: money needs a manual refund.
        log.error("Paid Razorpay order %s has no matching user", order_id)
        return False
    try:
        ledger_service.deposit(db, user, int(order["amount_paid"]), external_ref=order_id)
        db.commit()
    except IntegrityError:
        # The webhook and the browser raced; the other one credited it.
        db.rollback()
    return True


def valid_webhook(body: bytes, signature: str | None) -> bool:
    secret = settings.razorpay_webhook_secret
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
