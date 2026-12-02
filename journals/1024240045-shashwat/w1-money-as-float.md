# Week 1 : Money Stored as a Float

# Floating-Point Rupees

## Error:

While sketching the escrow amounts for the proposal, a
rupee value converted to paise came out one paisa short.

``` python
>>> int(19.99 * 100)
1998
>>> 0.1 + 0.2 == 0.3
False
```

## Relevant Context

My first draft of the data model kept amounts in rupees
as a Python `float` and converted to paise when needed:

``` python
budget: float = 19.99
amount_paise = int(budget * 100)   # 1998, not 1999
```

## Key Observation

`19.99` has no exact binary representation, so
`19.99 * 100` is `1998.9999999999998` and `int()`
truncates it.  In a ledger that must sum to exactly
zero, one lost paisa per transaction is a real bug, not
a display issue.

## Solution

Every amount that moves money is a whole number of
paise, stored as `BigInteger` and never converted
through a float.  From `app/models/ledger.py`:

``` python
# Negative is a debit, positive a credit. Whole paise, never a float.
amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
```

and the migration adds a database check so a zero
entry can never be written:

``` python
sa.CheckConstraint("amount_paise <> 0", name="ck_ledger_entries_nonzero"),
```

**Because**

Integers are exact, so `sum(amount_paise) == 0` is a
test that can actually pass.  Rupees are only produced
for display, by dividing at the very last step.
