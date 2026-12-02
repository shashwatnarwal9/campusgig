# Week 5 : Applying Twice to the Same Gig

# Check-Then-Insert Race

## Error:

A double-click on *Apply* sends two requests for the same
student and gig.  With the unique constraint in place, the
second insert is refused by the database:

```
ERROR:  duplicate key value violates unique constraint "uq_applications_gig_applicant"
DETAIL:  Key (gig_id, applicant_id)=(cccccccc-..., 22222222-...) already exists.
```

and, unhandled, that reaches the client as a 500.

## Relevant Context

The first version checked before inserting:

``` python
if application_repo.exists(db, gig.id, applicant.id):
    raise AlreadyApplied()
application_repo.create(db, gig_id=gig.id, applicant_id=applicant.id)
```

## Key Observation

Two requests can both pass the `exists` check before
either one inserts.  Only the database can decide "first
one wins" atomically.

## Solution

The constraint is the rule, and the service translates
its violation into a clean 409
(`app/services/application_service.py`):

``` python
try:
    application = application_repo.create(
        db, gig_id=gig.id, applicant_id=applicant.id, message=message, bid_paise=bid_paise
    )
    db.commit()
except IntegrityError as exc:  # unique(gig_id, applicant_id)
    db.rollback()
    raise AlreadyApplied() from exc
```

**Because**

A unique index cannot be raced: PostgreSQL serialises the
two inserts, and the loser gets a well-defined error that
maps to `already_applied`.
