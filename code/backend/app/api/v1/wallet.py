from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession, RequiredIdempotencyKey
from app.schemas.common import Page
from app.schemas.wallet import DepositRequest, WalletBalance, WalletEntry
from app.services import idempotency_service, ledger_service
from app.services.gig_service import MAX_PAGE_SIZE

router = APIRouter(prefix="/wallet", tags=["wallet"])


@router.get("", response_model=WalletBalance)
def my_balance(db: DbSession, current_user: CurrentUser):
    return WalletBalance(**ledger_service.balances(db, current_user))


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
    """Simulated top-up. No payment gateway exists; the ledger records value only."""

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
