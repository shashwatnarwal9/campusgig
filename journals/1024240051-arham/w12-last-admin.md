# Week 12 : Locking Out the Last Administrator

# Role Changes by Someone Else

## Error:

In my first version of role management, an
administrator could remove their own ADMIN role.  If they were the only
administrator, nobody would be left to grant the role
again, short of editing the database by hand.

## Relevant Context

``` python
def set_role(db: Session, user_id: uuid.UUID, admin: User, role: UserRole) -> User:
    user = user_repo.get_for_update(db, user_id)
    user.role = role
```

## Key Observation

Counting administrators before a demotion is racy (two
admins could demote each other at once).  A simpler rule
removes the problem entirely: nobody changes their own
role.

## Solution

`app/services/admin_service.py`:

``` python
def set_role(db: Session, user_id: uuid.UUID, admin: User, role: UserRole) -> User:
    """FR-2.8: only an existing administrator assigns administrator capability,
    and every change is audited. An administrator cannot change their own role,
    which also means the last administrator can never be demoted."""
    if user_id == admin.id:
        raise CannotChangeOwnRole()
```

The request returns 409 *"Administrators cannot change
their own role. Ask another administrator."*  Each real
change writes a `ROLE_CHANGED` audit entry with the old
and new role.  The very first administrator is created
from the command line with `python -m
app.scripts.make_admin`, which is audited with the system
as the actor.

**Because**

Whoever demotes an administrator is always a different,
still-active administrator, so there is always at least
one left.
