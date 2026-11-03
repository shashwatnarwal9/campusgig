# CampusGig — Project Plan

University-only gig marketplace for Thapar Institute. Access is restricted to
verified `@thapar.edu` accounts.

## Milestones

| # | Milestone | Contents | Status |
|---|-----------|----------|--------|
| 1 | Auth + Dashboard | Signup, login, logout, session, protected dashboard, read-only gig browsing, gig details | **Done** |
| 2 | Gig management | Gig posting, poster ownership rules, categories, profile files (avatar + resume) | **Done** (edit/delete and object storage still pending) |
| 3 | Applications | Apply to a gig, poster accept/decline/complete, applied-gigs report | **Done** as applications; priced bids and withdrawal still pending |
| 4 | Contracts | Awarded contract snapshots, participant access, status history and guarded transitions | **Done** |
| 5 | Escrow + Ledger | Double-entry ledger, escrow hold/release, balances, idempotency | **Done** (hold on award, simulated top-ups; release/refund/split exist as services, wired to the API in M6) |
| 6 | Delivery + Disputes | Deliverable upload, acceptance, dispute raise/resolve, Scheduler timeouts | **Done** (signed-URL storage on local disk; S3/MinIO is a later swap of one module) |
| 7 | Ratings + Reputation | Post-contract ratings, reputation aggregation | Not started |
| 8 | Admin + Reconciliation | Admin dispute resolution, ledger reconciliation reports, audit log | Not started |

Milestones 7–8 remain future work. Ratings, reputation, takedowns, ledger
reconciliation and the audit log are not represented as completed functionality.

## Milestone 5 scope

Implemented (SRS F7, FR-7.1 to FR-7.7):

1. `accounts`: one AVAILABLE and one HELD account per student, opened at
   registration (and backfilled by migration `0005`), plus one PLATFORM account
2. `ledger_transactions` / `ledger_entries`: integer paise, append-only (UPDATE,
   DELETE and TRUNCATE rejected by triggers), sum-to-zero with at least two
   entries verified by deferred constraint triggers at commit
3. Balances are always the sum of entries; no balance column exists. A deferred
   trigger also refuses any student account ending a transaction below zero
4. Escrow hold written by the award, under the contract and account row locks,
   in the same transaction; one hold and one settlement per contract enforced by
   partial unique indexes
5. `idempotency_keys`: per-user keys on `POST /wallet/deposits` (required) and
   `PATCH /applications/{id}` (optional), claimed before the operation so a
   concurrent duplicate blocks and then replays
6. Wallet API and page: balances, statement, simulated top-up

Decisions taken for this milestone:

- Funding is a simulated top-up from the platform account; there is no gateway.
- Release, refund and split (transitions 5, 6, 9, 10, 11) are implemented and
  tested in `escrow_service` but not exposed: they need the DELIVERED and
  DISPUTED states that Milestone 6 introduces.
- The existing poster "mark complete" action still moves no money.

## Milestone 1 scope

In scope:

1. Signup with institutional email (`@thapar.edu`, backend enforced)
2. Login
3. Logout (server-side session invalidation)
4. Authenticated session via HttpOnly cookie
5. Protected dashboard
6. Dashboard listing available (OPEN) gigs with search, filter, pagination
7. Gig details page

Added after the first pass, on request:

8. Top navbar with three destinations: Gigs, Applied, Profile
9. Gig posting from a floating + button
10. Applications: apply, poster accept/decline/complete, applied-gigs report
11. Profile: avatar upload, resume PDF upload, short description, signup details

Email OTP verification was built and then removed on request: signup creates the
account and redirects to login. Migration `0002` drops `email_verifications` and
`users.is_verified`. If verification is wanted later it comes back as its own
migration; the code is in git history.

`applications` is not the bidding milestone: there is no counter-offer, no
negotiated price and no contract. A student applies at the posted budget and the
poster says yes or no.

Out of scope: payments, escrow, ledger, contracts, bidding, bid acceptance,
deliverables, disputes, ratings, reputation, admin dispute resolution,
reconciliation, payment gateways.

Milestone 1 has **no gig-creation UI or API**. Gigs come from a development
seed script so the read-only browsing flow can be built and tested.

## Milestone 6 scope

Implemented (SRS FR-6.5, FR-6.6, FR-8.1 to FR-8.5; Figure 3.1 transitions 2 to 11):

1. Deliverables uploaded to a private object store through short-lived HMAC-signed
   URLs; the API records the object key, size and SHA-256, and re-hashes the stored
   file before accepting the client's hash. Deliverable rows are append-only
2. Poster confirmation (release), revision requests up to `MAX_REVISIONS`, and
   disputes from either party on delivered work, each under the contract row lock
3. Timeout sweeper: release when the confirmation window closes (transition 6) and
   a system dispute when the delivery deadline passes (transition 8). A
   confirmation racing the sweeper settles exactly once
4. Administrator evidence timeline (status history, deliverables with hashes and
   signed download links, the dispute) and rulings for the worker, the poster, or a
   split, each one balanced ledger transaction. An administrator who is a party to
   the contract cannot rule (BR-10); a resolved dispute cannot be edited
5. `python -m app.scripts.make_admin` promotes an existing account (BR-7)

Decisions taken for this milestone:

- Object storage is a local private folder behind signed URLs rather than S3 or
  MinIO; `object_store.py` is the only module that would change.
- The poster's "Mark complete" action was removed. An application becomes
  COMPLETED when its contract pays the worker (release or split), and "earned"
  is read from the ledger. A refunded contract leaves its application ACCEPTED.
- The sweeper runs as a background thread in the API process; row locks make
  more than one sweeper safe.

## Development sequence

Each step ends with tests run and reported before the next begins.

| Step | Work | Exit criteria |
|------|------|---------------|
| 0 | Planning docs (this file, ARCHITECTURE.md, README.md) | Plan reviewed |
| 1 | Backend foundation: config, DB, session, Alembic, `User` model, health endpoints, router skeleton, CORS | `pytest` green; migration applies; `/health/db` returns ok |
| 2 | Signup + `@thapar.edu` validation | domain, duplicate and password tests pass |
| 3 | Login, logout, `/auth/me`, session cookie, `get_current_user` dependency, login lockout | Session tests pass; full suite green |
| 4 | Frontend: Vite + React + TS, API client, `AuthProvider`, `/signup`, `/login`, protected route shell | `tsc --noEmit`, `eslint`, `vitest`, `vite build` all clean |
| 5 | End-to-end integration against real backend + real Postgres | Full happy path + 15 failure scenarios verified and reported |
| 6 | `Gig` model + `GET /api/v1/gigs` (paginated, searchable, filterable) + seed script + `/dashboard` UI | Backend tests green; dashboard renders live API data |
| 7 | `GET /api/v1/gigs/{id}` + `/gigs/:id` page | 404/error states handled; build green |
| 8 | Security + code audit, no new features | Audit report delivered |

## Definition of done for Milestone 1

- A new `@thapar.edu` user can sign up, land on the login page, log in, browse
  open gigs with search/filter/pagination, open a gig's detail page, and log out.
- Every rejection path in the brief is covered by an automated test.
- No secret, password, or password hash appears in any API response or log line.
- `alembic upgrade head` on an empty database produces the full schema.
