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


class WalletBalance(BaseModel):
    available_paise: int
    held_paise: int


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
