# Week 11 : A Second Upload Silently Accepted

# rowcount Is Not Reliable

## Error:

With file bytes stored in PostgreSQL for Vercel, uploads
were made write-once with `INSERT ... ON CONFLICT DO
NOTHING`, and success was read from `rowcount`.
Reproduced on the project database:

```
upload 1: rowcount = -1
upload 2: rowcount = -1
```

The second upload to the same key did nothing in the
database, yet looked exactly like the first.

## Relevant Context

``` python
result = db.execute(
    insert(StoredFile).values(...).on_conflict_do_nothing(index_elements=["bucket", "key"])
)
return result.rowcount != 0
```

## Key Observation

For this kind of ORM-level insert the driver reports
`-1` ("unknown"), not the number of rows written, so the
check could not tell a write from a conflict.

## Solution

Ask the database which row was written
(`app/repositories/file_repo.py`):

``` python
result = db.execute(
    insert(StoredFile)
    .values(...)
    .on_conflict_do_nothing(index_elements=["bucket", "key"])
    # rowcount is not reliable for ORM-level inserts (it can be -1), so ask
    # the database which row, if any, was written.
    .returning(StoredFile.key)
)
return result.scalar() is not None
```

A conflicting upload now gets 409 `object_already_exists`,
and stored deliverables are protected by a trigger:

```
ERROR:  stored files are never changed in place
ERROR:  deliverables are evidence and cannot be deleted
```

**Because**

`RETURNING` yields a row only when the insert happened, so
"written" and "already there" are finally different.
