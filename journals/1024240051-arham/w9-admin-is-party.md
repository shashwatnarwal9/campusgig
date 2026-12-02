# Week 9 : An Administrator Ruling on Their Own Dispute

# Separation of Roles

## Error:

While building the dispute console, we noticed that an
administrator is also a student who can post gigs and
take work.  With only a role check on the ruling route,
an administrator who was the poster or the worker on a
disputed contract could rule in their own favour and
release the escrow to themselves.

## Relevant Context

``` python
@router.post("/disputes/{dispute_id}/resolve", response_model=DisputeCase)
def resolve(...):   # under the /admin prefix, guarded by AdminUser
```

`AdminUser` only proves the caller *is* an administrator.

## Key Observation

The business rule BR-10 is about the *relationship*
between the administrator and the contract, which a role
check cannot express.

## Solution

`app/services/dispute_service.py` checks the parties
before any money moves:

``` python
contract = contract_repo.get_for_update(db, dispute.contract_id)
if contract is None:
    raise DisputeNotFound()
if admin.id in (contract.worker_id, contract.gig.poster_id):
    raise AdminIsParty()
```

which returns 403 *"An administrator cannot rule on a
dispute they are part of."*  A dispute is also resolved
only once: a database trigger rejects any edit to a
resolved dispute.

**Because**

Another administrator, who is not a party, has to make
the ruling, so no one can settle money in their own
favour.
