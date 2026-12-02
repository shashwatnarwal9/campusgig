# Week 2 : The Same Email Registered Twice

# Case-Insensitive Uniqueness

## Error:

Declaring the email column as `citext` on a fresh
database fails:

```
ERROR:  type "citext" does not exist
LINE 1: ...uuid PRIMARY KEY DEFAULT gen_random_uuid(), email citext NOT...
```

while a plain `text` column accepts both of these as
different users:

``` sql
INSERT INTO u2 VALUES ('Shashwat@thapar.edu'),('shashwat@thapar.edu');
-- INSERT 0 2
```

## Relevant Context

Email addresses are case-insensitive in practice, so a
unique constraint on `text` lets one person register
twice by changing a capital letter.

## Key Observation

`citext` makes comparison and uniqueness ignore case
*inside the database*, but it is an extension that must be
enabled first.

## Solution

Migration `0001_initial_schema.py` enables the extension
before creating the table:

``` python
op.execute("CREATE EXTENSION IF NOT EXISTS citext")
```

With `email citext UNIQUE`, the second insert is refused:

```
ERROR:  duplicate key value violates unique constraint "u3_email_key"
DETAIL:  Key (email)=(shashwat@thapar.edu) already exists.
```

The hashed email is a generated column, so it cannot
drift from the email either:
`email_hash text GENERATED ALWAYS AS (encode(sha256(lower(email::text)::bytea), 'hex')) STORED`.

**Because**

Uniqueness is enforced by PostgreSQL whatever case the
client sends, and the extension is part of the migration,
so every new database gets it.
