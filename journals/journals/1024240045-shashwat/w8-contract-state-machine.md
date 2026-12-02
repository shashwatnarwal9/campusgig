# Week 8 : Contract Status Changed from Anywhere

# One Transition Table

## Error:

In my first draft of the contract module, three routes
(deliver, confirm, dispute) each set `contract.status`
themselves.  Checked against the SRS diagram, nothing
stopped a released contract from being confirmed again,
and the status history row had to be remembered in
three separate places.

## Relevant Context

``` python
contract.status = ContractStatus.RELEASED   # in confirm()
contract.status = ContractStatus.DISPUTED   # in raise_dispute()
```

## Key Observation

The SRS state diagram has exactly eleven edges.  If the
code has more than one place that changes status, the
diagram and the code will drift apart.

## Solution

`app/services/contract_service.py` holds the diagram as
data, and `apply_transition` is the only function that
changes a status:

``` python
TRANSITIONS: dict[tuple[ContractStatus, Trigger], ContractStatus] = {
    (S.OPEN, Trigger.AWARD): S.ACCEPTED,
    (S.ACCEPTED, Trigger.DELIVER): S.DELIVERED,
    (S.DELIVERED, Trigger.REQUEST_REVISION): S.REVISION,
    (S.REVISION, Trigger.DELIVER): S.DELIVERED,
    (S.DELIVERED, Trigger.CONFIRM): S.RELEASED,
    (S.DELIVERED, Trigger.CONFIRMATION_TIMEOUT): S.RELEASED,
    (S.DELIVERED, Trigger.RAISE_DISPUTE): S.DISPUTED,
    (S.ACCEPTED, Trigger.DEADLINE_BREACH): S.DISPUTED,
    (S.DISPUTED, Trigger.RULE_FOR_WORKER): S.RELEASED,
    (S.DISPUTED, Trigger.RULE_FOR_POSTER): S.REFUNDED,
    (S.DISPUTED, Trigger.RULE_SPLIT): S.SPLIT,
}
```

``` python
target = TRANSITIONS.get((contract.status, trigger))
if target is None:
    raise InvalidStatusTransition(
        f"A contract that is {contract.status.lower()} cannot {trigger.value}."
    )
```

It also writes the history row every time, so a second
confirm now returns 409 *"A contract that is released
cannot confirm."*

**Because**

The diagram is in one dictionary that can be read
against the SRS line by line, and the history row cannot
be forgotten because it is written by the same function.
