# Week 3 : Logged In, Then Immediately Logged Out

# Sending the Session Cookie

## Error:

After a successful login, the next request,
`GET /api/v1/auth/me`, returned:

```
401 {"detail": {"code": "not_authenticated", "message": "Authentication required."}}
```

and the app sent the user straight back to the login
page.

## Relevant Context

In development the page is on `http://localhost:5173` and
the API on `http://localhost:8000`, so every API call is
cross-origin.  The calls were plain:

``` ts
await fetch(`${BASE_URL}/api/v1/auth/login`, { method: 'POST', body, headers });
```

## Key Observation

`fetch` defaults to `credentials: 'same-origin'`.  On a
cross-origin request the browser neither stores the
`Set-Cookie` from the login response nor sends the cookie
on later requests, so the server never sees the session.

## Solution

Every request in `src/services/apiClient.ts` includes
credentials:

``` ts
response = await fetch(buildUrl(path, query), {
  method,
  credentials: 'include',
  headers: Object.keys(headers).length ? headers : undefined,
  body: blob ?? formData ?? (body === undefined ? undefined : JSON.stringify(body)),
  signal,
});
```

The backend lists the dev origin explicitly in CORS with
`allow_credentials=True`.

**Because**

With `credentials: 'include'` the HttpOnly session cookie
travels on every call, and our code never has to read or
store a token itself.
