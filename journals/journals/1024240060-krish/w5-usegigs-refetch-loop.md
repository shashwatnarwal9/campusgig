# Week 5 : The Gig Board Kept Refetching

# Effect Dependencies and Object Literals

## Error:

With the filters wired up the naive way,
`GET /api/v1/gigs` is sent again on every render of the
board, even when no filter has changed.

## Relevant Context

The page built the query inline and the hook depended on
it:

``` tsx
const { page } = useGigs({ q, category, sort, page: pageNo });
```

``` ts
useEffect(() => {
  gigApi.list(query, controller.signal).then(...);
}, [query]);
```

## Key Observation

`{ q, category, ... }` is a *new object* on every render.
React compares dependencies by reference, so the effect
saw a "changed" query each time, fetched, set state,
re-rendered, and fetched again.

## Solution

`src/hooks/useGigs.ts` depends on the *value* of the
query, not the object:

``` ts
// Serialising the query keeps the effect from re-firing on every render just
// because the caller built a fresh object literal.
const key = JSON.stringify(query);

useEffect(() => {
  const controller = new AbortController();
  ...
  gigApi.list(JSON.parse(key) as GigQuery, controller.signal)
  ...
  return () => controller.abort();
}, [key, reloadKey]);
```

The `AbortController` also cancels a slow older request
when the filters change, so stale results never overwrite
newer ones.

**Because**

Two equal queries serialise to the same string, so the
effect runs only when a filter really changes.
