# Week 10 : Who Agreed to the Counter-Offer?

# Binding Prices

## Error:

While designing priced bids and counter-offers (FR-4.9),
the first design I sketched wrote the poster's counter
price straight into the amount used by the award.  A
poster could then
counter at Rs 300 on a Rs 500 bid and award immediately:
the escrow would hold Rs 300 for work the student had
only agreed to do for Rs 500.

## Relevant Context

``` python
def counter(application, counter_paise):
    application.bid_paise = counter_paise   # overwrites the student's price
```

## Key Observation

A price binds a person only after *that person* agrees
to it.  The counter is a proposal from the poster; it
becomes the price only when the applicant accepts it.

## Solution

Migration `0007` keeps both values side by side:

``` python
op.add_column("applications", sa.Column("bid_paise", sa.BigInteger(), nullable=True))
op.add_column("applications", sa.Column("counter_paise", sa.BigInteger(), nullable=True))
```

The poster's counter fills `counter_paise` only.  The
applicant's *accept counter* action copies it into
`bid_paise`.  An award always escrows `bid_paise` (or the
posted budget when it is null), never `counter_paise`.

**Because**

Neither side is ever charged or paid an amount it did
not agree to: the award uses the applicant's own price
until the applicant says otherwise.
