# Week 8 : Production Could Start with the Default Secret

# Refusing an Unsafe Boot

## Error:

The session and URL-signing secret had a development
default so that a fresh checkout runs.  Nothing stopped
a production deployment from starting with that same
public default.  After the fix, the same situation stops
the app at start-up:

```
pydantic_core._pydantic_core.ValidationError: 1 validation error for Settings
  Value error, AUTH_SECRET must be set to a unique value in production
```

## Relevant Context

``` python
DEFAULT_AUTH_SECRET = "dev-only-insecure-secret-change-me"

class Settings(BaseSettings):
    auth_secret: str = DEFAULT_AUTH_SECRET
```

Anyone who reads the repository knows the default, and
the deliverable signing key is derived from it.

## Key Observation

A configuration mistake that weakens security should
fail loudly at start-up, not run quietly.

## Solution

A model validator in `app/core/config.py`:

``` python
@model_validator(mode="after")
def _production_guards(self) -> "Settings":
    if self.is_production and self.auth_secret == DEFAULT_AUTH_SECRET:
        raise ValueError("AUTH_SECRET must be set to a unique value in production")
    return self
```

`tests/test_health_and_model.py` checks that the settings refuse
to load in production with the default.  (The audit's
SEC-004 notes that a weak *non-default* secret still
passes; that is recorded as a remaining risk.)

**Because**

The app cannot start in production until someone sets a
real secret in Vercel's environment.
