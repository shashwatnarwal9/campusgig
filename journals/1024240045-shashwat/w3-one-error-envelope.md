# Week 3 : Three Different Error Shapes

# One Error Envelope

## Error:

The frontend could not show a sensible message, because
FastAPI's default errors come back in different shapes:

``` python
404 : {'detail': 'Gig not found'}
422 : {'detail': [{'type': 'missing', 'loc': ['body', 'title'],
                   'msg': 'Field required', 'input': {}}]}
405 : {'detail': 'Method Not Allowed'}
```

`detail` is sometimes a string and sometimes a list.

## Relevant Context

My first routers raised `HTTPException` directly from the
business code:

``` python
raise HTTPException(status_code=404, detail="Gig not found")
```

so every service imported FastAPI and every error had a
free-text message with no stable code for the client to
check.

## Key Observation

Two problems at once: the client had no single shape to
parse, and the business rules could not be unit-tested
without the web framework.

## Solution

Services raise domain errors that carry a status and a
stable code (`app/core/errors.py`):

``` python
class AlreadyApplied(DomainError):
    status_code = 409
    code = "already_applied"
    message = "You have already applied to this gig."
```

and `app/main.py` turns *every* error, including
validation and framework errors, into one envelope:

``` python
def _error(status_code: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse(
        status_code=status_code, content={"detail": {"code": code, "message": message, **extra}}
    )
```

**Because**

The frontend now reads `detail.code` and `detail.message`
for every failure, and the services import nothing from
FastAPI.
