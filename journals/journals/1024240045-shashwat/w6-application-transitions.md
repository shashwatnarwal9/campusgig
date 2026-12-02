# Week 6 : Rejected Applications Coming Back to Life

# Allowed Status Transitions

## Error:

With the first version of the accept and decline
endpoint, nothing stopped a request from moving an
application from `REJECTED` back to `ACCEPTED`, or
accepting one that was already accepted.  Nothing in the
code said which moves were legal.

## Relevant Context

``` python
application.status = new_status   # whatever the client sent
db.commit()
```

## Key Observation

Status is a small state machine.  If the legal edges are
not written down in one place, every endpoint has to
remember them, and one of them will forget.

## Solution

A table of allowed edges in
`app/services/application_service.py`:

``` python
ALLOWED_TRANSITIONS: dict[ApplicationStatus, set[ApplicationStatus]] = {
    ApplicationStatus.APPLIED: {ApplicationStatus.ACCEPTED, ApplicationStatus.REJECTED},
    ApplicationStatus.ACCEPTED: set(),
    ApplicationStatus.REJECTED: set(),
    ApplicationStatus.COMPLETED: set(),
    # Only the applicant can withdraw (`withdraw`), never the poster.
    ApplicationStatus.WITHDRAWN: set(),
}
```

checked before any change:

``` python
if new_status not in ALLOWED_TRANSITIONS[application.status]:
    raise InvalidStatusTransition(
        f"An application cannot go from {application.status} to {new_status}."
    )
```

**Because**

Terminal states have an empty set, so no request can
leave them, and an illegal move is a 409 with a message
instead of silent corruption.
