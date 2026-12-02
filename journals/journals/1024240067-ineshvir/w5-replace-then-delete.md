# Week 5 : A Profile Pointing at a Deleted Picture

# Order of Replace and Delete

## Error:

Replacing an avatar by deleting the old file first and
then saving the new path has a bad failure mode: if the
database commit fails after the delete (for example a
dropped connection), the profile still points at the old
file, which no longer exists, and the page shows a broken
image.

## Relevant Context

``` python
storage_service.delete(user.avatar_path)
user.avatar_path = new_path
db.commit()
```

## Key Observation

Of the two possible failures, a leftover unused file is
harmless, but a profile pointing at nothing is a visible
bug.  The order should make the harmless one the only one
that can happen.

## Solution

`app/services/profile_service.py`:

``` python
def _replace_file(db: Session, user: User, field: str, new_path: str) -> Profile:
    """Point the user at the new file, then delete the old one.

    Order matters: if the delete fails we are left with a stray file, which is
    harmless. Deleting first would risk a profile pointing at nothing.
    """
    previous = getattr(user, field)
    setattr(user, field, new_path)
    db.commit()
    storage_service.delete(previous)
    return to_schema(user)
```

`storage_service.delete` is best effort and never raises
into the request.

**Because**

The database commit happens first, so the profile always
points at a file that exists (FR-5.7).
