"""Ledger reconciliation report (SRS FR-8.8).

Compares what the ledger holds against what the contracts say it should hold.
Every expected value is derived independently of the balance it is checked
against, so a bug in either side shows up as a failed check. Running the
report is an administrative action and is audited (NFR-20).
"""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.audit import AuditAction
from app.models.ledger import AccountKind
from app.models.user import User
from app.repositories import audit_repo, reconciliation_repo, user_repo
from app.repositories.reconciliation_repo import ACTIVE, SETTLED

MAX_ROWS = 50


def _check(code: str, label: str, expected: int, actual: int) -> dict:
    return {
        "code": code,
        "label": label,
        "expected": expected,
        "actual": actual,
        "ok": expected == actual,
    }


def build(db: Session) -> dict:
    deposited = reconciliation_repo.total_deposited(db)
    held_total = reconciliation_repo.balance_by_kind(db, AccountKind.HELD)
    available_total = reconciliation_repo.balance_by_kind(db, AccountKind.AVAILABLE)
    platform = reconciliation_repo.balance_by_kind(db, AccountKind.PLATFORM)
    owed = reconciliation_repo.escrow_owed(db)

    contract_mismatches = []
    bad_holds = 0
    bad_settlements = 0
    for position in reconciliation_repo.contract_positions(db):
        live = position["status"] in ACTIVE
        expected_held = position["amount_paise"] if live else 0
        if position["held_paise"] != expected_held:
            contract_mismatches.append(
                {
                    "contract_id": position["contract_id"],
                    "gig_title": position["gig_title"],
                    "status": position["status"],
                    "expected_held_paise": expected_held,
                    "actual_held_paise": position["held_paise"],
                }
            )
        # Transition 1 holds exactly once; a settled contract settled exactly once.
        if position["holds"] != 1:
            bad_holds += 1
        expected_settlements = 1 if position["status"] in SETTLED else 0
        if position["settlements"] != expected_settlements:
            bad_settlements += 1

    owed_by_poster = reconciliation_repo.owed_by_poster(db)
    held_by_owner = reconciliation_repo.held_by_owner(db)
    account_mismatches = []
    for owner_id in sorted(set(owed_by_poster) | set(held_by_owner), key=str):
        expected = owed_by_poster.get(owner_id, 0)
        actual = held_by_owner.get(owner_id, 0)
        if expected != actual:
            user = user_repo.get_by_id(db, owner_id)
            account_mismatches.append(
                {
                    "user_id": owner_id,
                    "roll_no": user.roll_no if user else None,
                    "expected_held_paise": expected,
                    "actual_held_paise": actual,
                }
            )

    checks = [
        _check(
            "ledger_sums_to_zero",
            "Every entry in the ledger sums to zero",
            0,
            reconciliation_repo.ledger_total(db),
        ),
        _check(
            "unbalanced_transactions",
            "Transactions with fewer than two entries or a non-zero sum",
            0,
            reconciliation_repo.unbalanced_transactions(db),
        ),
        _check(
            "platform_matches_deposits",
            "Platform account balance equals minus all simulated deposits",
            -deposited,
            platform,
        ),
        _check(
            "student_money_matches_deposits",
            "Student available plus held balances equal all deposits",
            deposited,
            available_total + held_total,
        ),
        _check(
            "escrow_matches_live_contracts",
            "Total held equals the agreed amount of every live contract",
            owed,
            held_total,
        ),
        _check(
            "contracts_with_wrong_escrow",
            "Contracts whose escrow differs from what their status requires",
            0,
            len(contract_mismatches),
        ),
        _check(
            "held_accounts_with_wrong_balance",
            "Held accounts that differ from their poster's live contracts",
            0,
            len(account_mismatches),
        ),
        _check(
            "contracts_without_one_hold",
            "Contracts without exactly one escrow hold",
            0,
            bad_holds,
        ),
        _check(
            "contracts_with_wrong_settlements",
            "Contracts settled more or less than once for their status",
            0,
            bad_settlements,
        ),
        _check(
            "overdrawn_accounts",
            "Student accounts below zero",
            0,
            reconciliation_repo.overdrawn_accounts(db),
        ),
    ]

    return {
        "generated_at": datetime.now(UTC),
        "ok": all(check["ok"] for check in checks),
        "checks": checks,
        "contract_mismatches": contract_mismatches[:MAX_ROWS],
        "account_mismatches": account_mismatches[:MAX_ROWS],
        "totals": {
            "deposited_paise": deposited,
            "available_paise": available_total,
            "held_paise": held_total,
            "platform_paise": platform,
            "escrow_owed_paise": owed,
        },
    }


def run(db: Session, admin: User) -> dict:
    report = build(db)
    try:
        audit_repo.record(
            db,
            action=AuditAction.RECONCILIATION_RUN,
            target_type="ledger",
            target_id=None,
            actor_id=admin.id,
            details={
                "ok": report["ok"],
                "failed_checks": [check["code"] for check in report["checks"] if not check["ok"]],
                "totals": report["totals"],
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return report
