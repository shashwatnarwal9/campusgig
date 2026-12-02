# Week 2 : A Balance Column Loses Updates

# Derived Balances

## Error:

While writing the SRS section on the wallet, I tested
the obvious design (a `balance` column updated in
place) with two connections that each read the balance
and then wrote it back.

```
request A read 500000 | request B read 500000
final balance: 670000 (expected 770000)
```

Rs 1,000 simply vanished.

## Relevant Context

The naive design, reproduced on a scratch table:

``` sql
CREATE TABLE wallet_demo (owner text PRIMARY KEY,
                          balance_paise bigint);
```

``` python
balance = read_balance(conn)          # both read 500000
write_balance(conn, balance + amount) # last writer wins
```

## Key Observation

Read-modify-write on a stored total is a lost update
whenever two requests overlap.  A stored total also has
no history, so after the fact there is no way to show
*why* a balance is what it is, which is exactly what a
dispute needs.

## Solution

There is no balance column at all.  A balance is the
sum of the ledger entries posted to an account
(`app/repositories/ledger_repo.py`):

``` python
def balance(db: Session, account_id: uuid.UUID) -> int:
    return int(
        db.scalar(
            select(func.coalesce(func.sum(LedgerEntry.amount_paise), 0)).where(
                LedgerEntry.account_id == account_id
            )
        )
    )
```

Money moves only by inserting a new balanced
transaction, under a row lock on the accounts involved.

**Because**

Inserts do not overwrite each other, so two concurrent
deposits both survive.  The balance can never drift from
the history, because it *is* the history.
