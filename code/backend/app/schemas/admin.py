import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app.models.contract import ContractStatus
from app.models.user import UserRole
from app.schemas.user import PosterPublic


class TakedownRequest(BaseModel):
    reason: Annotated[str, AfterValidator(str.strip), Field(min_length=10, max_length=1000)]


class RoleUpdate(BaseModel):
    role: UserRole


class AdminUserOut(BaseModel):
    """An administrator may see a student's email address (SRS Table 2.1)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    roll_no: str
    dept: str
    batch: int
    role: UserRole
    created_at: datetime


class AuditEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    # Null when the system acted.
    actor: PosterPublic | None
    action: str
    target_type: str
    target_id: uuid.UUID | None
    details: dict[str, Any]


class ReconciliationCheck(BaseModel):
    code: str
    label: str
    expected: int
    actual: int
    ok: bool


class ContractMismatch(BaseModel):
    contract_id: uuid.UUID
    gig_title: str
    status: ContractStatus
    expected_held_paise: int
    actual_held_paise: int


class AccountMismatch(BaseModel):
    user_id: uuid.UUID | None
    roll_no: str | None
    expected_held_paise: int
    actual_held_paise: int


class ReconciliationTotals(BaseModel):
    deposited_paise: int
    available_paise: int
    held_paise: int
    platform_paise: int
    escrow_owed_paise: int


class ReconciliationReport(BaseModel):
    generated_at: datetime
    ok: bool
    checks: list[ReconciliationCheck]
    contract_mismatches: list[ContractMismatch]
    account_mismatches: list[AccountMismatch]
    totals: ReconciliationTotals


class PlatformStats(BaseModel):
    """Aggregate counts any signed-in student may see. No per-person data."""

    registered_users: int
    new_users_7d: int
    open_gigs: int
    gigs_posted: int
    contracts_live: int
    contracts_completed: int
    ratings: int
    average_rating: float | None


class AdminOverview(PlatformStats):
    users_by_role: dict[str, int]
    gigs_by_state: dict[str, int]
    applications_by_status: dict[str, int]
    contracts_by_status: dict[str, int]
    open_disputes: int
    escrow_held_paise: int
    deposited_paise: int
