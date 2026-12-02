# Week 11 : Invalid URL on the Deployed Site

# Same-Origin API Calls

## Error:

For Vercel the SPA and the API share one origin, so
`VITE_API_BASE_URL` was set to an empty string.  Building
request URLs then failed.  Reproduced in Node:

```
> new URL("/api/v1/gigs", "")
TypeError: Invalid URL
```

## Relevant Context

``` ts
const url = new URL(`${BASE_URL}${path}`);
```

With a base such as `http://localhost:8000` this is an
absolute URL.  With an empty base it becomes
`new URL("/api/v1/gigs")`, which has no origin.

## Key Observation

An empty base URL should mean "the same origin as the
page", and `new URL` needs to be told what that is.

## Solution

`src/services/apiClient.ts`:

``` ts
function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  // The second argument only matters when BASE_URL is empty (same origin).
  const url = new URL(`${BASE_URL}${path}`, window.location.origin);
  ...
}
```

**Because**

The second argument is ignored when the first is already
absolute (development) and supplies the page's origin
when it is relative (production), so one line works in
both setups and the session cookie stays first-party.
