# Week 4 : Unbounded Page Size

# Bounded Pagination

## Error:

The first gig listing endpoint accepted any page size,
including absurd ones:

```
/v1/gigs?page_size=100000 -> 200 {'page_size': 100000}
/v1/gigs?page=-3          -> 200 {'page_size': 12}
```

One request could ask the database for every gig at
once, and a negative page was silently accepted.

## Relevant Context

``` python
@router.get("/gigs")
def list_gigs(page: int = 1, page_size: int = 12):
    ...
```

## Key Observation

Plain `int` parameters are only type-checked, not
range-checked.  The limit has to be part of the
parameter declaration so FastAPI rejects bad values
before any query runs (NFR-1, NFR-2).

## Solution

From `app/api/v1/gigs.py`:

``` python
page_size: Annotated[int, Query(ge=1, le=gig_service.MAX_PAGE_SIZE)] = 12,
```

with `MAX_PAGE_SIZE = 50`.  The same request now fails
validation:

```
/v2/gigs?page_size=100000 -> 422 'Input should be less than or equal to 50'
```

Every list response also carries
`{items, page, page_size, total, total_pages}`.

**Because**

Bounds declared on the parameter are enforced and
documented in the OpenAPI schema in one place, instead of
being re-checked by hand in each service.
