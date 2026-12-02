# Week 2 : Every Page Parsed Errors Differently

# A Single ApiError

## Error:

With each page doing its own `fetch` and its own error
handling, a validation error would be shown as
`[object Object]`, because `detail` was a list for 422s
and a string elsewhere.

## Relevant Context

``` ts
const res = await fetch(url);
if (!res.ok) setError((await res.json()).detail);
```

Once the backend moved to one envelope,
`{"detail": {"code", "message", "fields"?}}`, the
frontend still had many places to update.

## Key Observation

Only one module should know how to talk to the backend.
Pages should receive either data or a typed error.

## Solution

`src/services/apiClient.ts` is the only file that calls
`fetch`.  It turns every failure into an `ApiError`:

``` ts
const detail = (payload as { detail?: Record<string, unknown> } | null)?.detail;
throw new ApiError(
  response.status,
  (detail?.code as string) ?? 'unknown_error',
  (detail?.message as string) ?? 'Something went wrong. Please try again.',
  detail?.fields as ApiFieldError[] | undefined,
);
```

and pages call `errorMessage(error)`, which shows the
first field error if there is one.  A thrown network
failure becomes a `NetworkError` with its own message.

**Because**

There is one place to change if the error format ever
changes, and pages can branch on `error.code`
(for example `insufficient_funds`) instead of matching
message text.
