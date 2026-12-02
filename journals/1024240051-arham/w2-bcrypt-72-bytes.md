# Week 2 : A Long Password Crashed Registration

# bcrypt's 72-Byte Limit

## Error:

Hashing a long password with bcrypt 5.0:

```
ValueError: password cannot be longer than 72 bytes, truncate
manually if necessary (e.g. my_password[:72])
```

Unhandled inside `register`, this is a 500.

## Relevant Context

``` python
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"),
                         bcrypt.gensalt(BCRYPT_ROUNDS)).decode("utf-8")
```

The signup schema only had a minimum length.

## Key Observation

bcrypt works on at most 72 *bytes*, not characters.
Older versions silently truncated; the current version
raises.  A Hindi or emoji password reaches 72 bytes in far
fewer than 72 characters, so a character limit is not
enough.

## Solution

`app/core/security.py` records the limit:

``` python
# bcrypt rejects inputs longer than 72 bytes; request schemas cap password length
# to match so the limit is a validation error rather than a 500.
MAX_PASSWORD_BYTES = 72
```

and the registration schema rejects anything longer when
encoded as UTF-8, together with the rule of at least
eight characters with a letter and a digit.  The frontend
mirrors the same rule for instant feedback.

**Because**

The limit is now a 422 with a field message, decided
before bcrypt is ever called.
