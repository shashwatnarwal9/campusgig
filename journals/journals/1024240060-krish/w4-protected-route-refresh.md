# Week 4 : Refreshing a Page Bounced to Login

# Waiting for the Session Check

## Error:

Pressing F5 on `/applied` while signed in flashed the
login page, and after logging in again the user landed on
`/gigs` instead of the page they were on.

## Relevant Context

``` tsx
export function ProtectedRoute() {
  const { user } = useAuth();
  return user ? <Outlet /> : <Navigate to="/login" />;
}
```

`user` starts as `null` and is filled by `GET /auth/me`
after the first render.

## Key Observation

"Not known yet" and "not signed in" were the same value.
The guard redirected before the session check had
answered, and the redirect forgot where the user wanted
to go.

## Solution

`AuthProvider` has three states, `loading`,
`authenticated` and `anonymous`, and the guard waits for
the first answer (`src/routes/ProtectedRoute.tsx`):

``` tsx
// Without this, a browser refresh would flash the login page before /auth/me
// has had a chance to answer.
if (status === 'loading') {
  return (
    <div className="route-loading">
      <Spinner label="Checking your session" />
    </div>
  );
}

if (status === 'anonymous') {
  return <Navigate to="/login" replace state={{ from: location.pathname }} />;
}
```

and the login page sends the user back with
`navigate(state?.from ?? '/gigs', { replace: true })`.

**Because**

The guard only decides once the server has said who the
user is, and the attempted path travels through the
redirect.  (The guard is for convenience only; the API
checks every request itself.)
