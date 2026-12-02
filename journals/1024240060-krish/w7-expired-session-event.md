# Week 7 : The Page Still Showed a Dead Session

# Reacting to 401 Everywhere

## Error:

When a session expired (7 days) or was ended by logout in
another tab, the open tab kept showing the student's
name and navigation.  Every action then failed with
`401 not_authenticated`, but the app never went back to
the login page.

## Relevant Context

`AuthProvider` asked `GET /auth/me` once, on load.  After
that, the React state said "authenticated" no matter what
the server said.

## Key Observation

The server is the authority on sessions.  Any request
that gets a 401 has just learned that the session is gone,
and the auth state must hear about it, wherever the
request was made.

## Solution

The API client broadcasts an event on every 401
(`src/services/apiClient.ts`):

``` ts
if (response.status === 401) {
  // Lets the auth provider drop a session the server has already dropped.
  window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
}
```

and the provider listens (`src/context/AuthProvider.tsx`):

``` tsx
// The server can expire a session at any time; the API client tells us.
useEffect(() => {
  const handle = () => {
    setUser(null);
    setStatus('anonymous');
  };
  window.addEventListener(UNAUTHORIZED_EVENT, handle);
  return () => window.removeEventListener(UNAUTHORIZED_EVENT, handle);
}, []);
```

**Because**

No page has to remember to handle 401: the first failed
request flips the state to anonymous and the protected
route redirects to login.
