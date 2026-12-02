# Week 9 : Who May Upload and Download Deliverables?

# HMAC-Signed URLs

## Error:

Deliverables are private evidence.  A plain URL such as
`/api/v1/storage/contracts/<id>/<file>` would let anyone
who saw it download the file forever, and a key typed by
the client could contain `../` to reach other paths.

## Relevant Context

The API should decide *who* gets a link (only the worker
may upload; the parties and administrators may download),
but the transfer itself should not need a database lookup
per chunk.

## Key Observation

A link can carry its own permission if it is signed:
the method, the key, an expiry time and the filename,
signed with a server secret.

## Solution

`app/services/object_store.py` accepts only
server-generated keys and checks signature and expiry:

``` python
# Server-generated keys only, so a key can never carry a path or "..".
KEY_PATTERN = re.compile(r"^contracts/[0-9a-f]{32}/[0-9a-f]{32}$")
```

``` python
def verify(method: str, key: str, expires: int, signature: str, filename: str = "") -> None:
    if not KEY_PATTERN.match(key) or expires < time.time():
        raise InvalidSignature()
    expected = _signature(method, key, expires, filename)
    if not hmac.compare_digest(expected, signature):
        raise InvalidSignature()
```

The signing key is derived from `AUTH_SECRET` rather than
reusing it, and links live for 300 seconds.  A bad or
expired link gets 403 *"This link is invalid or has
expired."*

**Because**

Only the API can mint a valid link, a link works for one
method on one object for five minutes, and
`compare_digest` avoids leaking the signature through
timing.
