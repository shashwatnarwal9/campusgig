# Week 12 : Crediting One Razorpay Payment Twice

# Browser and Webhook Race

## Error:

A wallet top-up through Razorpay is confirmed twice: once
by the browser after Checkout, and once by Razorpay's
`order.paid` webhook.  When both arrive together, both
can pass a "not yet credited" check.  Reproduced at the
database level, the second credit is refused:

```
ERROR:  duplicate key value violates unique constraint "uq_ledger_transactions_external_ref"
DETAIL:  Key (external_ref)=(order_Pq7aXk2RZbW1Ff) already exists.
```

## Relevant Context

The simplest browser handler would trust the amount the
page sends after Checkout:

``` python
ledger_service.deposit(db, user, body.amount_paise)   # amount from the browser
```

so a modified request could also claim a larger amount
than was paid.

## Key Observation

Two separate problems: the *amount and owner* must come
from Razorpay, not the browser, and *one order* must
produce at most one DEPOSIT however many confirmations
arrive.

## Solution

The server fetches the order from Razorpay with its
secret, checks the owner, and credits Razorpay's
`amount_paid` (`app/services/payment_service.py`):

``` python
order = _call("GET", f"/orders/{order_id}")
if order.get("notes", {}).get("user_id") != str(user.id):
    raise PaymentNotFound()
return credit_order(db, order)
```

Migration `0011` stores the order id on the transaction
behind a partial unique index, and the loser of the race
is treated as success:

``` python
try:
    ledger_service.deposit(db, user, int(order["amount_paid"]), external_ref=order_id)
    db.commit()
except IntegrityError:
    # The webhook and the browser raced; the other one credited it.
    db.rollback()
return True
```

The webhook itself is accepted only with a valid
HMAC-SHA256 signature (`hmac.compare_digest`), else 403.

**Because**

The unique index makes "one order, one credit" a database
fact, so it holds even when the browser and the webhook
commit at the same instant.
