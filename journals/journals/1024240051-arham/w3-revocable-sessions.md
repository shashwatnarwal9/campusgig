# Week 3 : Logging Out Did Not Log Anyone Out

# Opaque Server-Side Sessions

## Error:

In the design review for login we considered signed JWTs
stored in the browser.  Walking through logout exposed
the problem: after "logout" a copied token keeps working
until it expires, because the server keeps no record of
it.

## Relevant Context

The SRS requires that logout invalidates the session
(FR-1.12) and that sessions expire after 7 days.  A
stateless token can only do the second.

## Key Observation

Revocation needs state on the server.  But storing the
raw token in the database would mean a database leak
hands out working sessions.

## Solution

An opaque random token goes to the browser in an
HttpOnly cookie, and only its SHA-256 hash is stored
(`app/core/security.py`):

``` python
def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
```

Logout deletes the `sessions` row, so the cookie is dead
immediately.  The cookie is `HttpOnly` and
`SameSite=Lax`, so page scripts cannot read it.

**Because**

The server decides on every request whether a session
exists.  A leaked database contains hashes, which cannot
be turned back into cookies.
