# Week 11 : A GET Request That Writes

# Reconciliation as POST

## Error:

My first draft of the reconciliation endpoint was
`GET /admin/reconciliation`.  Because every run must be
recorded in the audit log, a simple page refresh (or a
browser prefetch) would write a new audit entry, which
breaks our own rule that no GET changes state.

## Relevant Context

Reconciliation compares the ledger with what the
contracts require, in ten checks: total of all entries is
zero, every transaction balanced, platform balance equals
minus all deposits, student balances equal all deposits,
held total equals live contracts, and so on.

## Key Observation

Whether an endpoint is GET or POST is decided by its
side effects, not by whether it "mostly reads".

## Solution

`app/api/v1/admin.py`:

``` python
@router.post("/reconciliation", response_model=ReconciliationReport)
def run_reconciliation(db: DbSession, admin: AdminUser):
    """Compare ledger balances against what the contracts require (FR-8.8).

    A POST because each run is recorded in the audit log; GETs never write.
    """
    return reconciliation_service.run(db, admin)
```

The admin overview page calls it with a button, and the
result lists each check with expected and actual values,
plus any mismatching contracts and accounts.

**Because**

Every reconciliation run in the audit log now
corresponds to an administrator deliberately pressing
*Run*, and GET stays safe to repeat.
