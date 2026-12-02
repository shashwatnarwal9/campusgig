# Week 10 : Students Saw Admin Links on Phones

# One Rule for Both Navigations

## Error:

On a phone-width screen, a student's tab bar showed the
*Disputes* and *Admin* destinations.  Opening them gave
403 `admin_only` from the API, so no data leaked, but the
navigation was wrong.

## Relevant Context

The desktop sidebar already filtered admin-only items:

``` tsx
const items = NAV_ITEMS.filter((item) => !item.adminOnly || user?.role === 'ADMIN');
```

The phone tab bar in `AppLayout` was added later and
mapped over `NAV_ITEMS` directly.

## Key Observation

Two navigations rendered the same list, and only one of
them applied the role rule.  The rule belongs with the
data, applied identically in both.

## Solution

`src/layouts/AppLayout.tsx`:

``` tsx
// The tab bar is the phone-width sidebar, so it hides the same admin-only items.
const tabs = NAV_ITEMS.filter((item) => !item.adminOnly || user?.role === 'ADMIN');
```

and two tests in `admin.test.tsx`: *hides administrator
destinations from students on the phone tab bar* and
*shows them to administrators*.

**Because**

Both navigations now use the same `adminOnly` flag from
`navItems.tsx`, and a test fails if either forgets it.
(The server still checks every admin route; this is
about not showing dead links.)
