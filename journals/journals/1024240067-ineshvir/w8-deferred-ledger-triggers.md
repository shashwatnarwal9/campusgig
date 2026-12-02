# Week 8 : The Balance Check Fired Too Early

# Deferred Constraint Triggers

## Error:

Checked after each inserted row, like an ordinary
trigger, the ledger rule "every transaction sums to zero"
rejects the very first entry of every transaction,
because its partner has not been inserted yet.
Reproduced by forcing the check to run immediately
(`SET CONSTRAINTS trg_ledger_entries_balanced IMMEDIATE`):

```
ERROR:  ledger transaction bbbbbbbb-0000-0000-0000-000000000005 is unbalanced (1 entries, sum -1000)
CONTEXT:  PL/pgSQL function check_ledger_transaction_balanced() line 16 at RAISE
```

## Relevant Context

A deposit is two rows: `-amount` on the platform account
and `+amount` on the student's account.  Whatever order
they are inserted in, after the first row the sum is not
zero.

## Key Observation

The rule is about the *transaction as a whole*, so it
must be checked when the database transaction commits,
not after each statement.

## Solution

Migration `0005` declares the triggers as deferred
constraint triggers:

``` sql
CREATE CONSTRAINT TRIGGER trg_ledger_entries_balanced
AFTER INSERT ON ledger_entries
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_ledger_transaction_balanced()
```

The same is done for "no student account below zero".
Now both inserts succeed and the check runs at `COMMIT`,
where a truly unbalanced transaction is still rejected:

```
INSERT 0 2
ERROR:  ledger transaction bbbbbbbb-...-000000000001 is unbalanced (2 entries, sum -45000)
```

and an overdraft too:

```
ERROR:  account aaaaaaaa-...-000000000001 would be overdrawn (balance -5000)
```

**Because**

`INITIALLY DEFERRED` postpones the check to commit time,
when all entries of the transaction exist, so correct
transactions pass and wrong ones still cannot be saved.
