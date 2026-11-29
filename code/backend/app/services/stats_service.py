"""Platform statistics: the registered-user count and related metrics.

Everything is counted live from the database on each request, so the figures
grow with the platform and can never drift from the rows they describe.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.models.contract import ContractStatus
from app.models.gig import GigState
from app.models.ledger import AccountKind
from app.repositories import reconciliation_repo, stats_repo

SETTLED = (ContractStatus.RELEASED, ContractStatus.REFUNDED, ContractStatus.SPLIT)
LIVE = (
    ContractStatus.ACCEPTED,
    ContractStatus.DELIVERED,
    ContractStatus.REVISION,
    ContractStatus.DISPUTED,
)


def _sum(counts: dict[str, int], keys) -> int:
    return sum(counts.get(str(key), 0) for key in keys)


def platform(db: Session) -> dict:
    """What any signed-in student may see: aggregate counts only."""
    gigs = stats_repo.gigs_by_state(db)
    contracts = stats_repo.contracts_by_status(db)
    ratings_count, average = stats_repo.ratings(db)
    return {
        "registered_users": stats_repo.count_users(db),
        "new_users_7d": stats_repo.count_users(db, since=datetime.now(UTC) - timedelta(days=7)),
        "open_gigs": gigs.get(GigState.OPEN.value, 0),
        "gigs_posted": sum(gigs.values()),
        "contracts_live": _sum(contracts, LIVE),
        "contracts_completed": _sum(contracts, SETTLED),
        "ratings": ratings_count,
        "average_rating": average,
    }


def admin_overview(db: Session) -> dict:
    """The administrator's fuller picture, including money totals."""
    return {
        **platform(db),
        "users_by_role": stats_repo.count_by_role(db),
        "gigs_by_state": stats_repo.gigs_by_state(db),
        "applications_by_status": stats_repo.applications_by_status(db),
        "contracts_by_status": stats_repo.contracts_by_status(db),
        "open_disputes": stats_repo.open_disputes(db),
        "escrow_held_paise": reconciliation_repo.balance_by_kind(db, AccountKind.HELD),
        "deposited_paise": reconciliation_repo.total_deposited(db),
    }
