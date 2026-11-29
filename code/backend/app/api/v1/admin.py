import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import AdminUser, DbSession, IdempotencyKey
from app.api.v1.contracts import contract_detail
from app.models.delivery import Dispute
from app.models.user import UserRole
from app.schemas.admin import (
    AdminOverview,
    AdminUserOut,
    AuditEntryOut,
    ReconciliationReport,
    RoleUpdate,
    TakedownRequest,
)
from app.schemas.common import Page
from app.schemas.contract import DeliverableOut, DisputeOut
from app.schemas.dispute import (
    DisputeCase,
    DisputeResolve,
    DisputeSummary,
    EvidenceFile,
    TimelineEvent,
)
from app.schemas.gig import GigDetail
from app.schemas.user import PosterPublic
from app.services import (
    admin_service,
    dispute_service,
    idempotency_service,
    object_store,
    reconciliation_service,
    stats_service,
)
from app.services.gig_service import MAX_PAGE_SIZE

router = APIRouter(prefix="/admin", tags=["admin"])

OPEN_FILTER = {"open": True, "resolved": False, "all": None}
TIE_ORDER = {"DELIVERABLE": 0, "DISPUTE": 0, "STATUS": 1, "RULING": 2}


def _summary(dispute: Dispute) -> DisputeSummary:
    contract = dispute.contract
    return DisputeSummary(
        id=dispute.id,
        contract_id=contract.id,
        gig_title=contract.gig_title,
        amount_paise=contract.amount_paise,
        contract_status=contract.status,
        reason=dispute.reason,
        raised_by=dispute.raised_by,
        outcome=dispute.outcome,
        created_at=dispute.created_at,
        resolved_at=dispute.resolved_at,
    )


def _case(db: DbSession, dispute: Dispute) -> DisputeCase:
    contract = dispute.contract
    events: list[TimelineEvent] = [
        TimelineEvent(
            at=item.created_at,
            kind="STATUS",
            actor=item.actor,
            title=f"{item.previous_status} → {item.new_status}",
        )
        for item in contract.history
    ]
    for deliverable in contract.deliverables:
        link = object_store.signed_url("GET", deliverable.object_key, filename=deliverable.filename)
        events.append(
            TimelineEvent(
                at=deliverable.created_at,
                kind="DELIVERABLE",
                actor=deliverable.uploader,
                title=f"Deliverable uploaded: {deliverable.filename}",
                detail=deliverable.note,
                deliverable=EvidenceFile(
                    **DeliverableOut.model_validate(deliverable).model_dump(),
                    download_url=link.url,
                    download_expires_at=link.expires_at,
                ),
            )
        )
    events.append(
        TimelineEvent(
            at=dispute.created_at,
            kind="DISPUTE",
            actor=dispute.raised_by,
            title="Dispute raised" if dispute.raised_by else "Dispute opened by the system",
            detail=dispute.reason,
        )
    )
    if dispute.resolved_at is not None:
        events.append(
            TimelineEvent(
                at=dispute.resolved_at,
                kind="RULING",
                actor=PosterPublic.model_validate(dispute.resolved_by),
                title=f"Ruled: {dispute.outcome}",
                detail=dispute.resolution_note,
            )
        )
    # Rows written in one transaction share its start time, so ties fall back
    # to cause before effect: the file or dispute, then the status it caused.
    events.sort(key=lambda event: (event.at, TIE_ORDER[event.kind]))
    return DisputeCase(
        dispute=DisputeOut.model_validate(dispute),
        contract=contract_detail(db, contract),
        timeline=events,
    )


@router.get("/disputes", response_model=Page[DisputeSummary])
def list_disputes(
    db: DbSession,
    _admin: AdminUser,
    state: Literal["open", "resolved", "all"] = "open",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 12,
):
    items, total, total_pages = dispute_service.list_disputes(
        db, open_only=OPEN_FILTER[state], page=page, page_size=page_size
    )
    return Page[DisputeSummary](
        items=[_summary(dispute) for dispute in items],
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
    )


@router.get("/disputes/{dispute_id}", response_model=DisputeCase)
def get_dispute(dispute_id: uuid.UUID, db: DbSession, _admin: AdminUser):
    """The ordered evidence timeline, with the stored hash of every deliverable."""
    return _case(db, dispute_service.get(db, dispute_id))


@router.post("/disputes/{dispute_id}/resolve", response_model=DisputeCase)
def resolve_dispute(
    dispute_id: uuid.UUID,
    payload: DisputeResolve,
    db: DbSession,
    admin: AdminUser,
    idempotency_key: IdempotencyKey = None,
):
    """Rule for the worker, for the poster, or split. Clears the hold in one transaction."""

    def operation() -> dict:
        dispute = dispute_service.resolve(
            db,
            dispute_id,
            admin,
            outcome=payload.outcome,
            worker_share_paise=payload.worker_share_paise,
            note=payload.note,
        )
        return _case(db, dispute).model_dump(mode="json")

    return idempotency_service.run(
        db,
        user=admin,
        key=idempotency_key,
        endpoint=f"POST /admin/disputes/{dispute_id}/resolve",
        payload=payload.model_dump(mode="json"),
        operation=operation,
    )


# --- Milestone 8: takedowns, roles, audit log, reconciliation, statistics -----------


@router.post("/gigs/{gig_id}/takedown", response_model=GigDetail)
def take_down_gig(gig_id: uuid.UUID, payload: TakedownRequest, db: DbSession, admin: AdminUser):
    """Remove a prohibited open gig from the board (FR-8.8). Audited."""
    return admin_service.take_down_gig(db, gig_id, admin, payload.reason)


@router.get("/users", response_model=Page[AdminUserOut])
def list_users(
    db: DbSession,
    _admin: AdminUser,
    q: Annotated[str | None, Query(max_length=100)] = None,
    role: UserRole | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 20,
):
    items, total, total_pages = admin_service.list_users(
        db, q=q, role=role, page=page, page_size=page_size
    )
    return Page[AdminUserOut](
        items=[AdminUserOut.model_validate(user) for user in items],
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
    )


@router.post("/users/{user_id}/role", response_model=AdminUserOut)
def set_role(user_id: uuid.UUID, payload: RoleUpdate, db: DbSession, admin: AdminUser):
    """Grant or revoke administrator (FR-2.8). Only an administrator, never on themselves."""
    return admin_service.set_role(db, user_id, admin, payload.role)


@router.get("/audit", response_model=Page[AuditEntryOut])
def audit_log(
    db: DbSession,
    _admin: AdminUser,
    group: Literal["money", "admin"] | None = None,
    action: Annotated[str | None, Query(pattern=r"^[A-Z_]{3,64}$")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 25,
):
    """Read-only. Nothing in the API, administrators included, can change an entry."""
    items, total, total_pages = admin_service.audit_log(
        db, group=group, action=action, page=page, page_size=page_size
    )
    return Page[AuditEntryOut](
        items=[AuditEntryOut.model_validate(entry) for entry in items],
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
    )


@router.post("/reconciliation", response_model=ReconciliationReport)
def run_reconciliation(db: DbSession, admin: AdminUser):
    """Compare ledger balances against what the contracts require (FR-8.8).

    A POST because each run is recorded in the audit log; GETs never write.
    """
    return reconciliation_service.run(db, admin)


@router.get("/stats", response_model=AdminOverview)
def overview(db: DbSession, _admin: AdminUser):
    return stats_service.admin_overview(db)
