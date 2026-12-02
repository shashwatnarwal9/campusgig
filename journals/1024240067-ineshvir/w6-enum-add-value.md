# Week 6 : A New Enum Value That Could Not Be Used

# Migrating PostgreSQL Enums

## Error:

Adding `WITHDRAWN` to the gig state in the same
transaction that uses it:

```
ERROR:  unsafe use of new value "WITHDRAWN" of enum type gig_state
LINE 1: UPDATE gigs SET state = 'WITHDRAWN' WHERE id = 1;
HINT:  New enum values must be committed before they can be used.
```

and for the downgrade:

```
ERROR:  syntax error at or near "VALUE"
LINE 1: ALTER TYPE gig_state DROP VALUE 'CLOSED';
```

## Relevant Context

Gig withdrawal and application withdrawal (FR-3.7,
FR-4.8) needed a new value in two enums, and Alembic runs
each migration in one transaction.

## Key Observation

PostgreSQL can add an enum value inside a transaction but
cannot *use* it until that transaction commits, and it
cannot remove a value at all.

## Solution

Migration `0007` only adds the values, and nothing later
in the same migration uses them:

``` python
# ADD VALUE cannot be used in the same transaction that adds it, and nothing
# below uses the new values, so this migration is safe in one transaction.
op.execute("ALTER TYPE gig_state ADD VALUE IF NOT EXISTS 'WITHDRAWN'")
op.execute("ALTER TYPE application_status ADD VALUE IF NOT EXISTS 'WITHDRAWN'")
```

The downgrade rebuilds the type without the value:

``` python
def _recreate_enum(table: str, column: str, enum_name: str, values: tuple[str, ...], default: str):
    """PostgreSQL cannot drop an enum value, so the type is rebuilt without it."""
    op.execute(f"ALTER TYPE {enum_name} RENAME TO {enum_name}_old")
    op.execute(f"CREATE TYPE {enum_name} AS ENUM ({quoted})")
    ...
    op.execute(f"DROP TYPE {enum_name}_old")
```

Migration `0009` uses the same pattern for `TAKEN_DOWN`.

**Because**

The upgrade never touches the new value before commit,
and the downgrade works even though PostgreSQL has no
`DROP VALUE`.
