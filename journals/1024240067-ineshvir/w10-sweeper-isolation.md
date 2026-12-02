# Week 10 : One Bad Contract Stopped Every Payout

# Isolating Sweeper Failures

## Error:

The timeout sweeper releases payment when a 72-hour
review window lapses and opens a dispute when a delivery
deadline passes.  Processing all due contracts in one
transaction means a single failing contract rolls back
the whole pass, so every other expired contract waits
too.

## Relevant Context

``` python
for contract_id in due_ids:
    release_if_expired(db, contract_id, now)
db.commit()
```

The sweeper can also run in more than one place at once:
a background thread in development, on API requests and
from a daily cron in production.

## Key Observation

Each contract is independent.  It should be locked,
re-checked, settled and committed on its own, so one
failure affects only that contract and two sweepers can
never settle the same one twice.

## Solution

`app/services/sweeper_service.py` commits per contract:

``` python
for contract_id in ids:
    try:
        if step(db, contract_id, now):
            db.commit()
            done += 1
        else:
            db.rollback()
    except Exception:
        # One bad contract must not stop the rest; it is retried next sweep.
        db.rollback()
        log.exception("sweeper failed on contract %s", contract_id)
```

and each step re-reads the contract under a row lock
before acting:

``` python
contract = contract_repo.get_for_update(db, contract_id)
if (
    contract is None
    or contract.status is not ContractStatus.DELIVERED
    or contract.confirmation_deadline is None
    or contract.confirmation_deadline > now
):
    return False
```

**Because**

A failure is logged and retried on the next pass without
blocking others, and the lock plus the state check (and
the one-settlement index) make concurrent sweepers safe.
