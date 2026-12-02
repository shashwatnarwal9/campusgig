# Week 1 : Tests That Would Wipe the Dev Database

# A Separate Test Database

## Error:

The test harness empties every table between tests so
each test starts clean:

``` python
conn.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))
```

Run against the normal `DATABASE_URL`, `pytest` would
delete the seeded demo gigs and any accounts we had made
by hand.

## Relevant Context

Our `.env` points the app at
`postgresql+psycopg://postgres:postgres@localhost:5432/campusgig`,
and a test setup that simply imports the app reads the
same setting.

## Key Observation

The test database URL must be decided *before* any app
module reads configuration, and it must never be the
development database.  The schema should also come from
the real migrations, not from `create_all`, so a
migration that does not match the models fails the suite.

## Solution

`tests/conftest.py` derives a separate database by adding
`_test` to the name, unless `TEST_DATABASE_URL` is set:

``` python
def _test_database_url() -> str:
    explicit = os.environ.get("TEST_DATABASE_URL") or _from_env_file("TEST_DATABASE_URL")
    if explicit:
        return explicit
    base = (
        os.environ.get("DATABASE_URL")
        or _from_env_file("DATABASE_URL")
        or "postgresql+psycopg://postgres:postgres@localhost:5432/campusgig"
    )
    parts = urlsplit(base)
    return urlunsplit(parts._replace(path=parts.path.rstrip("/") + "_test"))


os.environ["DATABASE_URL"] = _test_database_url()
```

then builds it with `command.upgrade(config, "head")`.

**Because**

`campusgig_test` is created and truncated by the suite,
`campusgig` is never touched, and every test run also
proves the eleven migrations apply cleanly.
