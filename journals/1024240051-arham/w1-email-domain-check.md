# Week 1 : A Fake Domain Passed the Thapar Check

# Exact Domain Matching

## Error:

The obvious way to allow only Thapar students accepts
addresses that are not Thapar addresses at all:

``` python
>>> "student@fakethapar.edu".endswith("thapar.edu")
True
```

## Relevant Context

The proposal makes the `@thapar.edu` address the whole
membership test, so my first draft of the rule was:

``` python
if not email.endswith("thapar.edu"):
    raise EmailDomainNotAllowed()
```

## Key Observation

A suffix test matches *any* domain that ends in the same
letters (`fakethapar.edu`), and no suffix rule rejects
`student@thapar.edu.fake.com` once the check is relaxed
to "contains".  The domain has to be compared as a whole.

## Solution

Split on the last `@` and compare the entire domain,
case-insensitively (`app/services/auth_service.py`):

``` python
def assert_institutional_email(email: str) -> None:
    local, separator, domain = email.strip().lower().rpartition("@")
    if not separator or not local or domain != settings.allowed_email_domain:
        raise EmailDomainNotAllowed()
```

The tests register `student@fakethapar.edu` and
`student@thapar.edu.fake.com` and expect 400
`email_domain_not_allowed` for both.

**Because**

With email verification removed, this check is the only
thing keeping outsiders out, so it must be exact and must
run on the server, not only in the signup form.
