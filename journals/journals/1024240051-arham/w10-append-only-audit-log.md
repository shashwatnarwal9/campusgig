# Week 10 : An Audit Log Anyone Could Edit

# Append-Only by Trigger

## Error:

An audit log is only useful if the application cannot
rewrite it.  With a plain table, an `UPDATE` or `DELETE`
from any code path would succeed.  After adding the
trigger, both are refused:

```
INSERT 0 1
ERROR:  the audit log is append-only
CONTEXT:  PL/pgSQL function reject_audit_mutation() line 3 at RAISE
ERROR:  the audit log is append-only
CONTEXT:  PL/pgSQL function reject_audit_mutation() line 3 at RAISE
```

## Relevant Context

Every ledger transaction, ruling, takedown, role change
and reconciliation run writes an `audit_log` row
(NFR-20).  Without a database rule, nothing protects
those rows after they are written.

## Key Observation

"The code never updates it" is a convention.  A trigger
makes it a rule for every client of the database.

## Solution

Migration `0009` installs a trigger that raises on
`UPDATE`, `DELETE` and `TRUNCATE`:

``` sql
RAISE EXCEPTION 'the audit log is append-only'
```

and `app/repositories/audit_repo.py` only ever inserts,
inside the same transaction as the action it describes:

``` python
"""Append one entry. Never commits: it lands with the action it describes."""
```

**Because**

An action and its audit entry commit together or not at
all, and once written the entry cannot be changed by the
application.  (A database owner who disables triggers
still could; the report states this boundary.)
