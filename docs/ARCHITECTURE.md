# CampusGig — Architecture

Scope of this document: Milestones 1 to 8 (authentication, gigs, applications
and bids, contracts, escrow and ledger, delivery and disputes, ratings and
reputation, administration). Section H covers the Milestone 5 ledger, section I
the Milestone 6 contract lifecycle, section K Milestone 7, section L Milestone 8
and section M the production deployment.
Later milestones extend it; nothing here is designed to be thrown away.

## A. Proposed architecture

Two deployables plus a database:

```
React SPA (Vite)  --HttpOnly cookie-->  FastAPI  -->  PostgreSQL
                                            |
                                            +-->  MEDIA_ROOT (avatars, resumes)
```

Backend layering, strictly one direction:

```
api/ (routers)      HTTP only: request/response, status codes, dependencies
   |
services/           business rules: domain validation, session policy, lockout
   |
repositories/       all SQLAlchemy queries live here
   |
models/             SQLAlchemy ORM, the only place tables are declared
```

Rules:
- Routers never import SQLAlchemy models or build queries.
- Services never touch `Request`/`Response`/`HTTPException` — they raise domain
  errors that a single exception handler maps to HTTP status codes.
- Pydantic schemas are the only shapes crossing the API boundary; ORM objects
  are never serialised directly.
- `core/` holds config, security primitives, and errors; it imports nothing from
  the layers above.

### Why an opaque session token instead of a JWT

The brief requires logout to invalidate the session and requires an
"expired/invalid session" test. A stateless JWT cannot be revoked without adding
a denylist table — which is strictly more machinery than just storing the
session. So: a random 256-bit token in an HttpOnly cookie, its SHA-256 stored in
a `sessions` row. Logout deletes the row. Revocation, expiry, and "log out
everywhere" all come free, and there is no JWT library to keep patched.

## B. Folder structure

```
campusgig/
  README.md  .gitignore  docker-compose.yml  CampusGigSRSv3.pdf
  docs/PROJECT_PLAN.md  docs/ARCHITECTURE.md
  code/backend/
    app/
      main.py                  # app factory, CORS, exception handlers, router mount
      core/
        config.py              # pydantic-settings, env-driven
        security.py            # password hash, session token
        errors.py              # domain exceptions, mapped to HTTP in main.py
      db/
        base.py                # DeclarativeBase + TimestampMixin
        session.py             # engine, sessionmaker, get_db dependency
      models/
        user.py                # User, UserRole
        session.py             # UserSession
        gig.py                 # Gig, GigCategory, GigState
        application.py         # Application, ApplicationStatus
        contract.py            # Contract, ContractStatus, ContractStatusHistory
        ledger.py              # Account, LedgerTransaction, LedgerEntry, IdempotencyKey
      schemas/
        auth.py  user.py  gig.py  application.py  profile.py  common.py
        contract.py  wallet.py
      repositories/
        user_repo.py  session_repo.py  gig_repo.py  application_repo.py
        contract_repo.py  ledger_repo.py  idempotency_repo.py
      services/
        auth_service.py  gig_service.py
        application_service.py  profile_service.py  storage_service.py
        contract_service.py  ledger_service.py  escrow_service.py  idempotency_service.py
      api/
        deps.py                # DbSession, CurrentUser, cookie helpers
        v1/
          __init__.py          # APIRouter(prefix="/api/v1") aggregator
          auth.py  gigs.py  applications.py  contracts.py  wallet.py  profile.py  health.py
      seeds/
        seed_gigs.py           # dev data only, refuses to run in production
    alembic/versions/0001_initial_schema.py
                     0002_remove_email_verification.py
                     0003_applications_and_profile.py
                     0004_contracts.py
                     0005_escrow_ledger.py
    tests/
      conftest.py              # test DB, migrations, fixtures
      test_health_and_model.py  test_registration.py  test_auth_session.py
      test_gigs.py  test_applications.py  test_profile.py
      test_contracts.py  test_ledger.py
    alembic.ini  pyproject.toml  .env.example
  code/frontend/
    src/
      main.tsx  App.tsx
      routes/AppRoutes.tsx  ProtectedRoute.tsx  GuestRoute.tsx
      context/authContext.ts  AuthProvider.tsx
              profileContext.ts  ProfileProvider.tsx
      services/apiClient.ts  authApi.ts  gigApi.ts  applicationApi.ts  profileApi.ts
               contractApi.ts  walletApi.ts
      hooks/useAuth.ts  useGigs.ts  useProfile.ts
      lib/validation.ts  format.ts
      layouts/AppLayout.tsx  AuthLayout.tsx
      components/ui/{Button,TextField,SelectField,Alert,Spinner,EmptyState}.tsx
      components/gigs/{GigCard,SearchBar,FilterControls,Pagination,PostGigDialog}.tsx
      components/applications/{StatCard,StatusPill,ApplyPanel,ApplicantList}.tsx
      components/contracts/ContractStatusPill.tsx
      components/layout/{Sidebar,navItems}.tsx
      pages/{Login,Signup,Gigs,MyGigs,GigDetails,AppliedGigs,Contracts,ContractDetails,
             Wallet,Profile,NotFound}Page.tsx
      types/auth.ts  gig.ts  application.ts  profile.ts  wallet.ts
      styles/global.css
      __tests__/validation.test.ts  auth.test.tsx  myLists.test.tsx
                contracts.test.tsx  wallet.test.tsx
    index.html  vite.config.ts  tsconfig.json  eslint.config.js  .env.example
```

## C. Database design — Milestone 1

All primary keys are UUID (`gen_random_uuid()`, built into PostgreSQL 13+).
All timestamps are `timestamptz`, defaulted server-side.

### `users`

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | `gen_random_uuid()` |
| email | citext NOT NULL UNIQUE | stored normalised lowercase; `citext` makes uniqueness case-insensitive in the DB, not only in the app |
| email_hash | text NOT NULL, generated | `GENERATED ALWAYS AS (encode(sha256(lower(email::text)::bytea),'hex')) STORED` — satisfies the UML `emailHash` with zero application code, and it can never drift from `email` |
| password_hash | text NOT NULL | bcrypt |
| roll_no | text NOT NULL UNIQUE | |
| dept | text NOT NULL | |
| batch | integer NOT NULL | CHECK between 1900 and 2100 |
| role | user_role NOT NULL DEFAULT 'STUDENT' | enum: STUDENT, ADMIN |
| failed_login_attempts | integer NOT NULL DEFAULT 0 | |
| locked_until | timestamptz NULL | login lockout |
| bio | text NULL | short self-description |
| avatar_path | text NULL | path under MEDIA_ROOT, not a URL, so storage can change without a data migration |
| resume_path | text NULL | same, for the resume PDF |
| created_at / updated_at | timestamptz NOT NULL | `now()`; `updated_at` via ORM `onupdate` |

Indexes: unique on `email` and `roll_no`. `email_hash` gets no index of its own —
nothing in Milestone 1 looks a user up by hash, and it is derived from an already
unique column.

`role` is an enum so later milestones can extend it, but note the UML models
Poster and Worker as *capacities*, not account types: a user is a poster on gigs
they created and a worker on contracts they hold. Milestone 1 ships
`STUDENT`/`ADMIN` only. ADMIN is never assignable through registration — the
register schema has no `role` field at all and the service hardcodes `STUDENT`.

### `sessions`

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK -> users(id) ON DELETE CASCADE, indexed | |
| token_hash | text NOT NULL UNIQUE | SHA-256 of the cookie value; the raw token is never stored |
| expires_at | timestamptz NOT NULL, indexed | |
| created_at | timestamptz NOT NULL | |

### `applications`

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| gig_id | uuid FK -> gigs(id) ON DELETE CASCADE, indexed | |
| applicant_id | uuid FK -> users(id) ON DELETE CASCADE, indexed | |
| message | text NULL | optional note to the poster |
| status | application_status NOT NULL DEFAULT 'APPLIED' | enum: APPLIED, ACCEPTED, REJECTED, COMPLETED |
| created_at / updated_at | timestamptz NOT NULL | |

Constraint: `UNIQUE (gig_id, applicant_id)` — one application per person per gig,
enforced by the database rather than by a check-then-insert race in the service.
Index on `(applicant_id, status)` for the Applied page's per-status counts.

Not a bid: there is no counter-offer and no negotiated price. A student applies
at the posted budget and the poster answers. Priced bidding stays in Milestone 3.

### `gigs` (step 6)

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| poster_id | uuid FK -> users(id) ON DELETE RESTRICT, indexed | |
| title | text NOT NULL | CHECK length 5..200 |
| description | text NOT NULL | |
| category | gig_category NOT NULL | enum |
| budget | numeric(10,2) NOT NULL | CHECK > 0 — money is never a float |
| deadline | timestamptz NOT NULL | |
| duration_days | integer NULL | expected effort, CHECK 1..365. Distinct from the deadline: "two days of work, due in three weeks" |
| state | gig_state NOT NULL DEFAULT 'OPEN' | enum: OPEN, CLOSED. Milestone 1 browses OPEN only; CLOSED exists so the listing filter is provably doing something rather than passing by default |
| created_at / updated_at | timestamptz NOT NULL | |

Indexes: `(poster_id)`, `(category)`, and `(state, created_at DESC)` for the
default listing.
Search is `ILIKE '%term%'` over title and description.
`ponytail:` ILIKE scan is fine at seed-data scale; swap for a `tsvector` GIN
index when the gig table passes roughly 10k rows.

## D. Authentication design

**Registration**

```
POST /auth/register
  -> schema validation (email format, password strength, batch range)
  -> service: assert domain == thapar.edu  (case-insensitive, exact)
  -> service: assert email + roll_no unused
  -> bcrypt(password); insert user (role=STUDENT)
  -> 201 { user_id, email, message }
```

Registration deliberately does **not** create a session. The client sends the
student to `/login` with an "Account created" notice, so signing in is an
explicit act.

There is no email verification step, which makes the domain check the whole of
the access control. It is therefore backend-enforced, case-insensitive and
exact: normalise with `email.strip().lower()`, split on the last `@`, and
compare the **whole** domain for equality with `thapar.edu`. Suffix matching is
not used: `endswith("thapar.edu")` would accept `a@fakethapar.edu`, and no
suffix check handles `a@thapar.edu.fake.com`. Whole-domain equality rejects
every listed attack string by construction.

The trade-off this accepts: nothing proves the person controls the address they
typed. Re-adding verification is a new migration plus a service; the removed
version is in git history.

**Login**

```
POST /auth/login -> lookup by normalised email
  -> if locked_until > now: 429
  -> bcrypt verify (run a dummy verify when the user is missing, so an unknown
     account costs the same time as a wrong password)
  -> create session, Set-Cookie
  -> 200 { user }
```

Wrong password and unknown email return the identical 401 body
("Invalid email or password") with matching timing. Login failures increment
`failed_login_attempts`; 10 failures set `locked_until = now + 15 min`; a
successful login resets both.

**Session cookie**

`campusgig_session`, value = `secrets.token_urlsafe(32)`.
`HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` when `ENVIRONMENT=production`,
`Max-Age` = `SESSION_TTL_MINUTES` (default 7 days). Local dev
(`localhost:5173` -> `localhost:8000`) works with `Lax` because the SPA uses
`fetch(..., { credentials: "include" })` and CORS is configured with
`allow_credentials=True` and an explicit origin list — never `*`.

**Dependencies**

`get_current_user` reads the cookie, hashes it, loads the session, checks
expiry, and returns the user or raises 401. Routes opt in by declaring the
dependency; no per-route manual checks and no auth logic in route bodies.

## E. API endpoint plan

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | none | liveness (mounted at the root, outside the versioned API) |
| GET | `/health/db` | none | `SELECT 1` round trip |
| POST | `/api/v1/auth/register` | none | create the account; no session is issued |
| POST | `/api/v1/auth/login` | none | create session cookie |
| POST | `/api/v1/auth/logout` | session | delete session, clear cookie |
| GET | `/api/v1/auth/me` | session | safe user profile |
| GET | `/api/v1/gigs` | session | paginated list of OPEN gigs |
| POST | `/api/v1/gigs` | session | post a gig; poster is the session user |
| GET | `/api/v1/gigs/mine` | session | gigs I posted, any state |
| GET | `/api/v1/gigs/{gig_id}` | session | an OPEN gig, or any of my own |
| PATCH | `/api/v1/gigs/{gig_id}` | poster | edit an open, unawarded gig (FR-3.7) |
| POST | `/api/v1/gigs/{gig_id}/withdraw` | poster | withdraw an open, unawarded gig (FR-3.7) |
| POST | `/api/v1/gigs/{gig_id}/apply` | session | apply, optionally with `bid_paise` (FR-4.9) |
| GET | `/api/v1/gigs/{gig_id}/applications` | poster | who applied to my gig |
| GET | `/api/v1/applications/me` | session | my applications plus summary totals |
| PATCH | `/api/v1/applications/{id}` | poster | accept / decline (completion now comes from the contract) |
| POST | `/api/v1/applications/{id}/withdraw` | applicant | withdraw a pending application (FR-4.8) |
| POST | `/api/v1/applications/{id}/counter` | poster | counter-offer a price (FR-4.9) |
| POST | `/api/v1/applications/{id}/accept-counter` | applicant | the counter-offer becomes the bid |
| GET | `/api/v1/profile` | session | my profile |
| PATCH | `/api/v1/profile` | session | update the bio |
| POST | `/api/v1/profile/avatar` | session | upload a profile picture |
| POST | `/api/v1/profile/resume` | session | upload a resume PDF |
| GET | `/api/v1/contracts` | session | contracts where I am poster or worker |
| GET | `/api/v1/contracts/{id}` | participant | contract terms, history, amount still in escrow |
| GET | `/api/v1/wallet` | session | available and held balances, in paise |
| GET | `/api/v1/wallet/entries` | session | my ledger entries, newest first, paginated |
| POST | `/api/v1/wallet/deposits` | session + `Idempotency-Key` | simulated top-up |
| POST | `/api/v1/contracts/{id}/deliverables/upload-url` | worker | object key + short-lived signed PUT address |
| PUT | `/api/v1/storage/{key}` | signature | upload the file; returns its size and SHA-256 |
| POST | `/api/v1/contracts/{id}/deliverables` | worker | record the upload (key + hash); ACCEPTED/REVISION -> DELIVERED |
| GET | `/api/v1/contracts/{id}/deliverables/{did}/download-url` | participant or admin | short-lived signed GET address |
| GET | `/api/v1/storage/{key}` | signature | the file, always as an `application/octet-stream` attachment |
| POST | `/api/v1/contracts/{id}/revision` | poster | DELIVERED -> REVISION |
| POST | `/api/v1/contracts/{id}/confirm` | poster | DELIVERED -> RELEASED, pays the worker |
| POST | `/api/v1/contracts/{id}/dispute` | participant | DELIVERED -> DISPUTED, funds stay held |
| GET | `/api/v1/admin/disputes` | admin | dispute queue (`state` = open, resolved or all) |
| GET | `/api/v1/admin/disputes/{id}` | admin | evidence timeline with hashes and download links |
| POST | `/api/v1/admin/disputes/{id}/resolve` | admin | RELEASED / REFUNDED / SPLIT ruling |
| POST | `/api/v1/contracts/{id}/ratings` | participant, settled | rate the other party once (FR-8.6) |
| GET | `/api/v1/users/{id}/reputation` | session | reputation recomputed from settled contracts (FR-8.7) |
| GET | `/api/v1/stats` | session | live platform totals, including the registered-user count |
| POST | `/api/v1/admin/gigs/{id}/takedown` | admin | take down a prohibited open gig (FR-8.8) |
| GET | `/api/v1/admin/users` | admin | search accounts (emails visible to admins) |
| POST | `/api/v1/admin/users/{id}/role` | admin, not self | grant or revoke ADMIN (FR-2.8) |
| GET | `/api/v1/admin/audit` | admin | the audit log, filterable (NFR-20) |
| POST | `/api/v1/admin/reconciliation` | admin | ledger reconciliation report, audited (FR-8.8) |
| GET | `/api/v1/admin/stats` | admin | platform totals with breakdowns and money |
| GET | `/api/v1/internal/sweep` | `Bearer CRON_SECRET` | one sweeper pass, for the host's scheduler |
| GET | `/media/{path}` | session | avatars and resumes by random UUID name (was public until FR-5.8) |

`GET /api/v1/gigs` query params, all validated server-side by Pydantic:
`page` (>=1, default 1), `page_size` (1..50, default 12), `q` (<=100 chars),
`category` (enum), `min_budget` / `max_budget` (>=0, max >= min),
`deadline_before`, `sort` (`newest` | `deadline` | `budget_asc` | `budget_desc`).

Response envelope: `{ items, page, page_size, total, total_pages }`.

Status codes: 200 ok, 201 created, 400 malformed, 401 unauthenticated,
403 not the owner, 404 not found, 409 duplicate or bad state transition,
413 file too large, 415 wrong file type, 422 schema validation, 429 locked.

`/gigs/mine` is declared before `/gigs/{gig_id}` so "mine" is not parsed as a UUID.

**Application status transitions.** Only the gig's poster drives these, and only
forwards: `APPLIED -> ACCEPTED | REJECTED`, `ACCEPTED -> COMPLETED`. Nothing
leaves `REJECTED` or `COMPLETED`. Accepting also closes the gig and rejects the
other pending applications, so one gig cannot end up with five accepted workers.

**Earnings are not payments.** `earned` is the sum of `gigs.budget` over the
applicant's COMPLETED applications. No money moves anywhere in this release; the
Applied page states this under the report cards.
Error body is always `{ "detail": { "code": "SNAKE_CASE", "message": "..." } }`.

`UserPublic` (returned by `/me`): `id, email, roll_no, dept, batch, role,
created_at`. `PosterPublic` (embedded in gigs): `id, dept, batch,
roll_no` — no email, no hash, no internal fields.

## F. Frontend route plan

| Route | Guard | Page |
|---|---|---|
| `/` | — | redirect to `/dashboard` or `/login` |
| `/signup` | guest-only | Signup, then redirect to `/login` (email passed via router state, not the URL) |
| `/login` | guest-only | Login |
| `/gigs` | protected | Gigs board: search, filters, pagination, and the + button that posts a gig |
| `/gigs/:gigId` | protected | Gig details; apply, or manage applicants if it is yours |
| `/applied` | protected | Applied gigs: report cards and the application list |
| `/profile` | protected | Avatar, resume, bio, signup details |
| `/dashboard` | — | redirect to `/gigs`, the page's former name |
| `*` | — | NotFound |

`AuthProvider` calls `GET /auth/me` once on mount to rehydrate the session after
a refresh, exposing `{ user, status: 'loading' | 'authenticated' | 'anonymous',
login, logout, refresh }`. `ProtectedRoute` renders a spinner while
`status === 'loading'` — otherwise a refresh flashes the login page — then
redirects to `/login` carrying the attempted path. The API client is a single
`request()` wrapper over native `fetch` with `credentials: 'include'`,
`VITE_API_BASE_URL` from env, and a 401 handler that clears auth state. No
`axios`; no URLs scattered through components.

## G. Security considerations

| Risk | Control |
|---|---|
| Non-Thapar signup | Backend exact-domain check, the only access control now that verification is gone; the frontend check is UX only |
| Unproven email ownership | **Accepted risk.** Nothing confirms the signer-up controls the address. Re-add verification if that matters |
| Password disclosure | bcrypt (cost 12); `password_hash` absent from every response schema; no password in any log or exception |
| Session theft via XSS | HttpOnly cookie; the token never reaches JS; nothing auth-related in localStorage |
| CSRF | `SameSite=Lax` + explicit CORS allowlist + no state-changing GETs. A double-submit token is deferred; `Lax` already blocks cross-site POSTs. `ponytail:` add a CSRF token if a future flow ever needs `SameSite=None` |
| Session fixation / replay | Token generated server-side per login, stored hashed, deleted on logout |
| Login brute force | Per-account lockout after 10 failures for 15 minutes |
| Account enumeration | Identical 401 body and timing for unknown email and wrong password |
| Privilege escalation | `role` is not part of any request schema; register hardcodes STUDENT |
| IDOR / data leakage | Gig responses use `PosterPublic`; ORM objects never serialised directly |
| Injection | SQLAlchemy parameter binding only; no string-built SQL |
| Unbounded queries | `page_size` capped at 50; every list endpoint paginated |
| Malicious uploads | File type decided by magic bytes, never the client's Content-Type; size capped while streaming, not after; stored under a random UUID name so a client filename can never carry a path or a second extension |
| Uploaded file exposure | Avatars and resumes are served from `/media` under unguessable UUID names - a capability URL, not an access check. Deliverables never go there: they live under `DELIVERABLE_ROOT` and are reachable only through HMAC-signed links that expire after `SIGNED_URL_TTL_SECONDS`, issued only to the contract's parties or an administrator |
| Malicious deliverables | Downloads are always `application/octet-stream` attachments with `nosniff`, so an uploaded HTML or SVG file cannot run script on the API origin. Content scanning (NFR-21) is still deferred |
| Evidence tampering | Objects are write-once (a second upload to a key is refused); deliverable rows are append-only; the stored file is re-hashed before a deliverable is accepted |
| Privilege escalation on gigs | `poster_id` and `state` are absent from `GigCreate`; the poster is the session user and new gigs are always OPEN |
| Acting on someone else's gig | Status changes and the applicant list check `gig.poster_id` against the session user, so an applicant cannot promote their own application |
| Secret leakage | All secrets from env; `.env.example` holds placeholders only; `.env` gitignored; the app refuses to boot in production with a default `AUTH_SECRET` |
| Transport | `Secure` cookie plus HTTPS assumed in production |

Explicitly deferred to later milestones: per-IP rate limiting (needs a shared
store), refresh-token rotation, audit logging, 2FA, virus scanning of uploads.

`ponytail:` uploads live on local disk. That is correct for one process and wrong
the moment a second app instance exists, because the two would not share files.
`storage_service` is the only module that touches the filesystem, so swapping in
S3 or MinIO is a change to that file alone.

## H. Escrow and ledger (Milestone 5)

```
award (PATCH /applications/{id} ACCEPTED, optional Idempotency-Key)
  -> idempotency_service: replay stored answer, or claim the key (blocks a concurrent twin)
  -> application_service.decide: lock gig, re-read application, check transition
  -> contract_service.create_for_award: insert contract, lock it, OPEN -> ACCEPTED
  -> escrow_service.hold: lock poster AVAILABLE account, check balance,
     ledger_service.post(available -amount, held +amount)
  -> store response on the key; COMMIT  (deferred triggers verify sum = 0, no overdraft)
```

| Table | Notes |
|---|---|
| `accounts` | `owner_id` (null only for the single PLATFORM row), `kind` AVAILABLE / HELD / PLATFORM, unique `(owner_id, kind)` |
| `ledger_transactions` | `reason` (DEPOSIT, ESCROW_HOLD, ESCROW_RELEASE, ESCROW_REFUND, ESCROW_SPLIT), `contract_id` (required for every reason except DEPOSIT), `actor_id`. Partial unique indexes: one hold per contract, one settlement per contract |
| `ledger_entries` | `transaction_id`, `account_id`, `amount_paise` bigint, non-zero; negative = debit |
| `idempotency_keys` | unique `(user_id, key)`, `endpoint`, SHA-256 of endpoint + body, stored JSON response |

Rules and where they live:

- **Sum to zero, at least two entries**: `ledger_service.post` checks first;
  deferred constraint triggers on both ledger tables check again at commit.
- **Append-only**: row triggers reject UPDATE/DELETE and statement triggers
  reject TRUNCATE on both ledger tables. A correction is a compensating
  transaction. (The SRS says to revoke privileges from the application role;
  the app connects as the table owner, so triggers are used instead.)
- **No stored balances**: a balance is `SUM(amount_paise)` over an account.
- **No overdraft**: the hold locks the poster's AVAILABLE row (`FOR UPDATE`)
  before reading the balance, which serialises concurrent awards by the same
  poster; a deferred trigger refuses any non-platform account below zero.
- **Idempotency**: the key row is inserted before the operation runs and is
  committed with it. A failed operation rolls the claim back, so the same key
  can be retried. The same key with a different body returns
  `422 idempotency_key_reused`.

Settlement (`escrow_service.release / refund / split`) clears the whole hold in
one balanced transaction: two entries for release or refund, three for a split.
The caller must hold the contract row lock and validate the Figure 3.1
transition; Milestone 6 adds those callers.

## I. Contract lifecycle (Milestone 6)

`contract_service.TRANSITIONS` is Figure 3.1 as a table of
`(state, trigger) -> state`; `apply_transition` is the only code that changes a
contract's status, and anything not in the table is a 409. Every caller locks
the contract row first and re-reads its state under the lock.

| # | Edge | Who | Ledger effect |
|---|---|---|---|
| 1 | OPEN -> ACCEPTED | poster awards | hold |
| 2 / 4 | ACCEPTED or REVISION -> DELIVERED | worker submits a deliverable | none |
| 3 | DELIVERED -> REVISION | poster, while `revisions_used < MAX_REVISIONS` | none |
| 5 | DELIVERED -> RELEASED | poster confirms | release |
| 6 | DELIVERED -> RELEASED | sweeper, when `confirmation_deadline` passes | release |
| 7 | DELIVERED -> DISPUTED | either party | none |
| 8 | ACCEPTED -> DISPUTED | sweeper, when `deadline` passes | none |
| 9 / 10 / 11 | DISPUTED -> RELEASED / REFUNDED / SPLIT | administrator (not a party) | release / refund / split |

Upload flow (SRS Figure 2.8): the worker asks for an upload ticket, PUTs the file
straight to the signed address (the server streams it to a temporary file, caps
the size, hashes it, then hard-links it into place so a key is written once),
then submits the key and the browser-computed SHA-256. The server re-hashes the
stored file and refuses a mismatch before recording the deliverable.

The sweeper (`app/jobs/sweeper.py`) runs in a daemon thread started by the API
lifespan. Each contract is its own transaction under its row lock, so when a
poster's confirmation and the sweeper race, whichever locks second finds the
contract already released and writes nothing: exactly one settlement.

Tables added by migration `0006`: `deliverables` (append-only; key, SHA-256,
size, display filename) and `disputes` (one per contract; the raised part is
frozen and a ruling can be recorded once). `contract_status_history.actor_id`
became nullable for system transitions.

## J. Development sequence

See the table in [PROJECT_PLAN.md](PROJECT_PLAN.md). Order: foundation ->
signup -> login/session -> frontend auth -> end-to-end integration ->
gig list + dashboard -> gig details -> audit. Each step runs its tests and
reports failures honestly before the next step starts.

## K. Ratings and reputation (Milestone 7)

`ratings` (migration 0008): `contract_id`, `rater_id`, `ratee_id`, `score`
(1 to 5), optional `comment`. Constraints: unique `(contract_id, rater_id)`, no
self-rating, comment length. A BEFORE INSERT trigger refuses a rating unless the
contract is RELEASED, REFUNDED or SPLIT and the pair is exactly its poster and
worker; UPDATE, DELETE and TRUNCATE are refused, so a reputation cannot be moved
by editing history. `rating_service.rate` locks the contract like every other
contract action, and a stranger gets the same 404 as for a contract read.

Reputation is derived, never stored (SRS: "recomputable from settled contracts").
`rating_service.summaries` runs three grouped queries for any number of students
(score counts by capacity, settled contracts as worker, settled contracts as
poster), so the applicant list costs the same for one applicant or fifty.
Capacity (worker or poster) is read from the contract each time.

## L. Administration (Milestone 8)

- **Audit log** (`audit_log`, migration 0009): actor (null for the system),
  action, target type and id, JSON details; append-only by trigger.
  `ledger_service.post` is the only path that writes ledger transactions, so it
  is the one place that audits money (`LEDGER_<reason>`). Dispute rulings,
  takedowns, role changes and reconciliation runs write their own entries. Every
  entry is in the same transaction as its action.
- **Takedowns**: `gigs` gains `takedown_reason`, `taken_down_by_id`,
  `taken_down_at` (all or none, by CHECK) and the TAKEN_DOWN state. Only an OPEN
  gig can be taken down. Its poster and administrators can still open it.
- **Roles**: `admin_service.set_role` locks the user row; an administrator cannot
  change their own role, so the last administrator cannot be removed.
  `make_admin` is the bootstrap for the first one.
- **Reconciliation** (`reconciliation_service`): every expected figure comes from
  the contracts and every actual figure from the ledger: ledger sum, unbalanced
  transactions, platform vs deposits, student money vs deposits, total held vs
  live contracts, per-contract escrow, per-poster held accounts, one hold per
  contract, settlements matching status, overdrawn accounts. The test suite
  writes a balanced release behind the escrow service's back, which every
  database rule accepts, and the report flags it.

## M. Production deployment

```
Browser --same origin--> Vercel
                          |-- static SPA (code/frontend/dist)
                          |-- api/index.py (FastAPI, one Python function, sin1)
                          |      /api/*, /media/*, /health*, /docs
                          |-- Cron: GET /api/v1/internal/sweep (daily)
                          v
                    Neon PostgreSQL (sin1): all tables, including stored_files
```

- Same origin: the SPA is built with an empty `VITE_API_BASE_URL`, so the session
  cookie (HttpOnly, Secure, SameSite=Lax) is first-party.
- `DATABASE_POOL=null`: a connection per request through Neon's pooler, with
  psycopg prepared statements off (transaction-mode pooling cannot keep them).
- `STORAGE_BACKEND=database`: `object_store` and `storage_service` keep bytes in
  `stored_files` (bucket `media` or `deliverables`). Same keys, signatures and
  hashing as the disk backend; deliverables stay write-once and undeletable.
- The sweeper cannot run as a thread, so `SWEEPER_ON_REQUEST` runs a throttled,
  non-blocking pass from API requests, and Vercel Cron calls the internal sweep
  endpoint as a backstop. Row locks make concurrent passes safe.

