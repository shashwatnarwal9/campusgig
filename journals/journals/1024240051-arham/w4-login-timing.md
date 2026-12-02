# Week 4 : Login Speed Revealed Who Has an Account

# Timing-Safe Login

## Error:

The messages for "no such account" and "wrong password"
were already identical, but the response *time* was not.
Measured locally:

```
wrong password on a real account: 232 ms; unknown email (no hash check): 0.000 ms
```

Anyone could tell registered emails apart by timing.

## Relevant Context

``` python
user = user_repo.get_by_email(db, data.email)
if user is None:
    raise InvalidCredentials()          # returns at once
if not verify_password(data.password, user.password_hash):
    raise InvalidCredentials()          # bcrypt, ~0.2 s at cost 12
```

## Key Observation

bcrypt at cost 12 is deliberately slow.  Skipping it for
unknown emails makes the fast path a signal.

## Solution

Spend the same bcrypt work when the account is missing
(`app/core/security.py`):

``` python
def burn_password_cycles() -> None:
    """Spend the same time a real verify would, so a missing account and a wrong
    password are indistinguishable from the outside."""
    bcrypt.checkpw(b"campusgig-timing-equaliser", _dummy_hash())
```

``` python
if user is None:
    # Equalise timing so a missing account costs the same as a wrong password.
    burn_password_cycles()
    raise InvalidCredentials()
```

**Because**

Both failures now cost one bcrypt check and return the
same 401 `invalid_credentials` body.
