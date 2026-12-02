# Week 7 : Two Winners for One Gig

# Serialising Awards

## Error:

The code audit of 27 October 2026 raised this as a
High-severity finding:

> BE-001 Concurrent accepts can produce multiple winners.
> Two applicants may both become accepted and gig may
> close with multiple workers.

## Relevant Context

The accept path read the application, checked it, and
wrote, with nothing stopping a second accept for a
different applicant of the same gig in parallel:

``` python
application = application_repo.get(db, application_id)
if application.status is ApplicationStatus.APPLIED:
    application.status = ApplicationStatus.ACCEPTED
    gig.state = GigState.CLOSED
```

## Key Observation

The two requests touch *different* application rows, so
row locks on the applications do not help.  The thing
both requests share is the gig.

## Solution

Every decision takes the gig row lock first and re-reads
the application after waiting
(`app/services/application_service.py`):

``` python
# Serialize every decision for a gig. Refresh the application after taking
# the lock because another request may have changed it while we waited.
gig = gig_repo.get_for_update(db, application.gig_id)
if gig is None:
    raise GigNotFound()
db.refresh(application)
```

As a backstop, contracts have a unique `gig_id`, and a
violation is reported as `contract_already_exists`
(409).  A threaded test fires two accepts at once and
asserts exactly one contract.

**Because**

`SELECT ... FOR UPDATE` on the shared gig row makes the
second award wait; when it wakes up the gig is CLOSED and
its applicant has been rejected, so the transition check
refuses it.
