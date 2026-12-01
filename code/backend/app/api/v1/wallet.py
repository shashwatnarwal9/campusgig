import json
from typing import Annotated

from fastapi import APIRouter, Header, Query, Request, status
from starlette.concurrency import run_in_threadpool

from app.api.deps import CurrentUser, DbSession, RequiredIdempotencyKey
from app.core.config import settings
from app.core.errors import InvalidSignature, SimulatedDepositsDisabled
from app.schemas.common import Page
from app.schemas.wallet import (
    ConfirmRequest,
    ConfirmResult,
    DepositRequest,
    OrderCreated,
    OrderRequest,
    WalletBalance,
    WalletEntry,
)
from app.services import idempotency_service, ledger_service, payment_service
from app.services.gig_service import MAX_PAGE_SIZE

router = APIRouter(prefix="/wallet", tags=["wallet"])


@router.get("", response_model=WalletBalance, response_model_exclude_none=True)
def my_balance(db: DbSession, current_user: CurrentUser):
    key_id = settings.razorpay_key_id if payment_service.enabled() else None
    return WalletBalance(**ledger_service.balances(db, current_user), razorpay_key_id=key_id)


@router.get("/entries", response_model=Page[WalletEntry])
def my_statement(
    db: DbSession,
    current_user: CurrentUser,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 20,
):
    items, total, total_pages = ledger_service.statement(
        db, current_user, page=page, page_size=page_size
    )
    return Page[WalletEntry](
        items=[WalletEntry.from_entry(entry) for entry in items],
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
    )


@router.post("/deposits", response_model=WalletBalance, status_code=status.HTTP_201_CREATED)
def deposit(
    payload: DepositRequest,
    db: DbSession,
    current_user: CurrentUser,
    idempotency_key: RequiredIdempotencyKey,
):
    """Simulated top-up, only while no payment gateway is configured."""
    if payment_service.enabled():
        raise SimulatedDepositsDisabled()

    def operation() -> dict:
        ledger_service.deposit(db, current_user, payload.amount_paise)
        return WalletBalance(**ledger_service.balances(db, current_user)).model_dump(mode="json")

    return idempotency_service.run(
        db,
        user=current_user,
        key=idempotency_key,
        endpoint="POST /wallet/deposits",
        payload=payload.model_dump(mode="json"),
        operation=operation,
    )


@router.post("/payments/orders", response_model=OrderCreated, status_code=status.HTTP_201_CREATED)
def create_payment_order(payload: OrderRequest, current_user: CurrentUser):
    """Open a Razorpay order; the page shows its UPI QR in Razorpay Checkout."""
    if not payment_service.enabled():
        raise SimulatedDepositsDisabled("Real payments are not configured on this server.")
    return payment_service.create_order(current_user, payload.amount_paise)


@router.post("/payments/confirm", response_model=ConfirmResult)
def confirm_payment(payload: ConfirmRequest, db: DbSession, current_user: CurrentUser):
    """Called by the page after Checkout reports success. Safe to repeat."""
    return ConfirmResult(credited=payment_service.confirm(db, current_user, payload.order_id))


@router.post("/payments/webhook", include_in_schema=False)
async def razorpay_webhook(
    request: Request,
    db: DbSession,
    x_razorpay_signature: Annotated[str | None, Header()] = None,
) -> dict[str, bool]:
    """Razorpay's `order.paid` event: credits payments whose browser tab closed
    before the page could confirm. Authenticated by HMAC, not by session."""
    body = await request.body()
    if not payment_service.valid_webhook(body, x_razorpay_signature):
        raise InvalidSignature()
    event = json.loads(body)
    if event.get("event") == "order.paid":
        order = event["payload"]["order"]["entity"]
        await run_in_threadpool(payment_service.credit_order, db, order)
    return {"ok": True}
