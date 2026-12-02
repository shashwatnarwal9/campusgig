# Week 9 : A Retried Top-Up Paid Twice

# Idempotency Keys

## Error:

With the wallet in place, I looked at what happens when
the network drops *after* the server commits a deposit
but *before* the browser gets the answer.  The browser
shows an error, the student clicks again, and a second
DEPOSIT is posted.  Nothing in the request said "this is
the same top-up as before".

## Relevant Context

The naive route:

``` python
@router.post("/deposits")
def deposit(body: DepositRequest, user: CurrentUser, db: DbSession):
    ledger_service.deposit(db, user, body.amount_paise)
    db.commit()
```

## Key Observation

A retry has to be recognisable.  The client must send a
key that identifies one user action, and the server must
remember the answer for that key in the *same*
transaction as the money movement.

## Solution

`app/services/idempotency_service.py` claims the key
first, runs the operation, stores the response and
commits all three together:

``` python
existing = idempotency_repo.get(db, user.id, key)
if existing is not None:
    return _replay(existing, request_hash)

try:
    record = idempotency_repo.claim(
        db, user_id=user.id, key=key, endpoint=endpoint, request_hash=request_hash
    )
except IntegrityError:
    # Another request claimed this key and has now committed its answer.
    db.rollback()
    existing = idempotency_repo.get(db, user.id, key)
    ...
    return _replay(existing, request_hash)

try:
    body = operation()
    record.response_body = body
    db.commit()
```

Reusing a key for a *different* body is refused with
422 `idempotency_key_reused`.

**Because**

If the first attempt committed, the retry finds the
stored answer and replays it.  If it failed, the claim
rolled back with it, so the retry runs normally.  A
concurrent duplicate blocks on the unique
`(user_id, key)` index and then replays.
