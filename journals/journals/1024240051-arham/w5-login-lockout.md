# Week 5 : Unlimited Password Guesses

# Per-Account Lockout

## Error:

Nothing limited how many passwords could be tried against
one account.  A script could keep calling
`POST /api/v1/auth/login` for the same email.

## Relevant Context

The SRS asks for a 15-minute lockout after 10 failures
(FR-1.13).  The `users` table already had
`failed_login_attempts` and `locked_until` columns.

## Key Observation

The counter has to be checked *before* the password is
verified, otherwise a locked account still leaks whether
a guess was right.

## Solution

`app/services/auth_service.py`:

``` python
if user is not None and user.locked_until is not None and user.locked_until > _now():
    raise AccountLocked()
```

``` python
def _register_failed_login(db: Session, user: User) -> None:
    user.failed_login_attempts += 1
    if user.failed_login_attempts >= settings.login_max_failures:
        user.locked_until = _now() + timedelta(minutes=settings.login_lockout_minutes)
        user.failed_login_attempts = 0
    db.commit()
```

A locked account gets 429 `account_locked`; a successful
login resets the counter.

**Because**

Guessing against one account is capped at ten tries per
fifteen minutes.  (It does not limit guesses spread across
many accounts; network-level rate limiting is listed as
future work in the report.)
