# Week 11 : Works Five Times, Fails on the Sixth

# ON CONFLICT and a Partial Index

## Error:

Looking up the single PLATFORM account started failing on
long-lived connections.  Reproduced with psycopg
prepared statements:

```
call 1: ok
call 2: ok
call 3: ok
call 4: ok
call 5: ok
call 6: InvalidColumnReference: there is no unique or exclusion
        constraint matching the ON CONFLICT specification
```

## Relevant Context

There is exactly one platform account, guaranteed by a
*partial* unique index:

``` python
op.create_index(
    "uq_accounts_single_platform", "accounts", ["kind"],
    unique=True, postgresql_where=sa.text("kind = 'PLATFORM'"),
)
```

and the lookup used `INSERT ... ON CONFLICT` with the
predicate as a bound parameter:

``` sql
INSERT INTO accounts (owner_id, kind) VALUES (NULL, 'PLATFORM')
ON CONFLICT (kind) WHERE kind = %(k)s DO NOTHING
```

## Key Observation

After five executions of a prepared statement,
PostgreSQL may switch to a *generic* plan that does not
know the parameter's value.  It can then no longer prove
that `kind = $1` matches the index predicate
`kind = 'PLATFORM'`, so no index is found.

## Solution

Spell the predicate out in SQL
(`app/repositories/ledger_repo.py`):

``` python
.on_conflict_do_nothing(
    # A literal, not a bound parameter: PostgreSQL can only match a
    # partial unique index when the predicate is spelled out in SQL.
    index_elements=["kind"],
    index_where=text("kind = 'PLATFORM'"),
)
```

`tests/test_platform_account.py` runs the lookup fifteen
times on one connection so the bug cannot come back.

**Because**

With a literal predicate the statement text itself
matches the index, whatever plan PostgreSQL chooses.
