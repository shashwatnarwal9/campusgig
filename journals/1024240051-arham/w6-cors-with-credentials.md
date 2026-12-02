# Week 6 : Any Website Could Read a Student's Session Data

# CORS Wildcard with Credentials

## Error:

During development the CORS setting was a wildcard so
that the Vite dev server could call the API.  Testing it
with a foreign origin and a session cookie showed that
the API invited *any* site to read the response:

```
wildcard: Access-Control-Allow-Origin=https://evil.example Access-Control-Allow-Credentials=true
```

## Relevant Context

``` python
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_credentials=True)
```

The frontend sends `credentials: 'include'`, so the
session cookie travels with every request.

## Key Observation

Browsers refuse a literal `*` together with credentials,
so Starlette, when given `"*"` with
`allow_credentials=True`, *reflects the request's
origin* instead.  The effect is that any website a
signed-in student visits could call the API with the
student's cookie and read the answer.

## Solution

List the allowed origins explicitly, read from
`FRONTEND_URL` (comma-separated), in `app/main.py`:

``` python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,  # explicit list; never "*" with credentials
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Idempotency-Key"],
    expose_headers=["Content-Disposition"],
)
```

The same foreign-origin request now gets no
`Access-Control-Allow-Origin` header, so the browser
blocks it:

```
explicit: Access-Control-Allow-Origin=None
```

**Because**

Only the origins we name can read credentialed responses.
In production the SPA and the API share one origin on
Vercel, so the cookie is first-party anyway.
