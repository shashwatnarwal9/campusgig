import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.models.ledger import AccountKind, LedgerEntry, LedgerReason

# A simulated top-up is capped at the largest gig budget (Rs 10,00,000, see
# GigCreate), so one top-up can always cover any single award.
MAX_DEPOSIT_PAISE = 1_000_000_00


class DepositRequest(BaseModel):
    # Whole paise only (FR-7.6). `strict` refuses 12.5 and "1250".
    amount_paise: Annotated[int, Field(strict=True, gt=0, le=MAX_DEPOSIT_PAISE)]


# Razorpay refuses orders under Rs 1.
MIN_GATEWAY_PAISE = 100


class OrderRequest(BaseModel):
    amount_paise: Annotated[int, Field(strict=True, ge=MIN_GATEWAY_PAISE, le=MAX_DEPOSIT_PAISE)]


class OrderCreated(BaseModel):
    key_id: str
    order_id: str
    amount_paise: int


class ConfirmRequest(BaseModel):
    # Goes into a gateway URL path, so only Razorpay's own id shape is accepted.
    order_id: Annotated[str, Field(pattern=r"^order_[A-Za-z0-9]{1,40}$")]


class ConfirmResult(BaseModel):
    credited: bool


class WalletBalance(BaseModel):
    available_paise: int
    held_paise: int
    # Set on GET /wallet when real payments are on; the page then opens Checkout.
    razorpay_key_id: str | None = None


class WalletEntry(BaseModel):
    id: uuid.UUID
    transaction_id: uuid.UUID
    reason: LedgerReason
    account_kind: AccountKind
    amount_paise: int
    contract_id: uuid.UUID | None
    gig_title: str | None
    created_at: datetime

    @classmethod
    def from_entry(cls, entry: LedgerEntry) -> "WalletEntry":
        contract = entry.transaction.contract
        return cls(
            id=entry.id,
            transaction_id=entry.transaction_id,
            reason=entry.transaction.reason,
            account_kind=entry.account.kind,
            amount_paise=entry.amount_paise,
            contract_id=entry.transaction.contract_id,
            gig_title=contract.gig_title if contract else None,
            created_at=entry.created_at,
        )
