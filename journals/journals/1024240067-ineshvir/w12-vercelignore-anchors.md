# Week 12 : The Deployment Shipped Without Our Code

# Anchoring Ignore Patterns

## Error:

After the repository was restructured into `code/backend`
and `code/frontend`, an ignore rule meant for the *old*
top-level folders also matched the new ones.  Checked
with git's matcher, which uses the same pattern syntax:

```
.gitignore:3:backend/   code/backend/app/main.py
.gitignore:4:frontend/  code/frontend/src/App.tsx
```

Both real code folders were excluded from the upload.

## Relevant Context

`.vercelignore` contained:

```
backend/
frontend/
```

## Key Observation

A pattern without a leading `/` matches a folder of that
name at *any* depth, so `backend/` also matches
`code/backend/`.

## Solution

Anchor the patterns to the repository root
(`.vercelignore`):

```
# Stale top-level folders from the pre-restructure layout (anchored: code/* must ship).
/backend/
/frontend/
```

Checked again, nothing under `code/` is ignored:

```
anchored:
(nothing ignored)
```

**Because**

A leading `/` ties the pattern to the root, so only the
stale top-level folders are skipped.
