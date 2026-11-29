# CampusGig

A university-only gig marketplace for Thapar Institute. Only verified
`@thapar.edu` accounts can register and use the platform.

**Status: Milestones 1–8 implemented and deployed.**
Live at **https://campusgig-jade.vercel.app** (Vercel + Neon PostgreSQL).
See [PROJECT_PLAN.md](docs/PROJECT_PLAN.md) for milestones and
[ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design.

## What Milestone 1 does

Signup with an institutional `@thapar.edu` email, login, logout, and an
authenticated session in an HttpOnly cookie. Signup creates the account and sends
the student straight to the login page; there is no email verification step, so
the backend `@thapar.edu` domain check is the access control.

Behind the login there are six pages, reachable from the sidebar, plus a
dispute queue for administrators:

| Page | What it does |
|---|---|
| **Gigs** (`/gigs`) | Live platform figures (registered students, open gigs, completed contracts, average rating), then open gigs with search, category, budget and deadline filters, sorting and pagination. **Post a gig**: title, scope, category, pay, expected duration and deadline. |
| **My Gigs** (`/my-gigs`) | Gigs you posted, in any state, with pagination. |
| **Applied** (`/applied`) | Every gig you applied for, filterable by status, with report cards for earned value, work in progress, total applications and replies pending. |
| **Contracts** (`/contracts`) | Contracts where you are the poster or the worker: frozen terms, status history and the amount held in escrow. |
| **Wallet** (`/wallet`) | Available and escrowed balances, a ledger statement, and simulated top-ups. |
| **Admin** (`/admin`) | Administrators only: platform statistics, ledger reconciliation, users and roles (`/admin/users`) and the audit log (`/admin/audit`). |
| **Disputes** (`/admin/disputes`) | Administrators only: the dispute queue, each case's evidence timeline, and the ruling form. |
| **Profile** (`/profile`) | Profile picture, resume (PDF), a short description, and the read-only details captured at signup. |

A gig's detail page lets you apply with a message. If the gig is yours, you see
the applicants instead and can accept, decline or mark the work complete;
accepting closes the gig and declines the others.

Milestone 4 adds contracts for accepted applications, with contract details and
guarded status transitions.

Milestone 5 adds escrow on a double-entry ledger. Every student has an available
and a held account; a **Wallet** page (`/wallet`) shows both balances and a
statement, and lets a student add funds. Accepting an applicant moves the gig's
budget from the poster's available account into their held account in the same
transaction as the award, and is refused with `insufficient_funds` if the
balance does not cover it. Money-moving requests take an `Idempotency-Key`
header, so a retried request replays the first answer instead of moving funds
twice.

Milestone 6 adds delivery, review and disputes, following the contract state
machine in the SRS (Figure 3.1). On the contract page:

- the **worker** uploads a deliverable straight to a short-lived signed address;
  the browser sends its SHA-256 and the server checks it against the stored file;
- the **poster** confirms (escrow is paid to the worker), requests a revision (up
  to `MAX_REVISIONS`), or raises a dispute; the worker can also dispute;
- if the poster does nothing, a background **sweeper** releases payment when the
  review window (`CONFIRMATION_WINDOW_HOURS`) closes, and opens a dispute when a
  delivery deadline passes with nothing delivered;
- an **administrator** reviews a disputed contract from its evidence timeline,
  downloads each file to check it against its recorded hash, and rules for the
  worker, for the poster, or a split. An administrator can never rule on their
  own contract.

The poster's old "Mark complete" button is gone: an application now becomes
COMPLETED when its contract pays the worker, and the Applied page's "earned"
figure is what escrow actually paid out.

Milestones 2 and 3 are now complete too: a poster can **edit or withdraw** a gig
until it is awarded, an applicant can **withdraw** a pending application, and an
applicant can **bid** their own price; the poster can **counter-offer**, and the
award escrows whatever price the applicant agreed to.

Milestone 7 adds **ratings and reputation**: once a contract settles, each party
rates the other once (1 to 5, optional comment). Reputation is recomputed from
settled contracts every time it is shown: on the applicant list, beside a gig's
poster, and on your profile.

Milestone 8 adds **administration**: taking down a prohibited open gig, a ledger
**reconciliation report** that checks every balance against what the contracts
require, granting and revoking administrator from Admin > Users, and an
append-only **audit log** of every money movement and administrative action.

Administrators cannot be created through signup. The first one is bootstrapped
with `python -m app.scripts.make_admin someone@thapar.edu` (from `code/backend`);
after that the script refuses (unless `--force`) and administrators manage roles
from Admin > Users, so every change is made by an administrator and audited.
Locally the sweeper runs inside the API process; `python -m app.jobs.sweeper
--once` runs a single pass by hand.

**No real money moves.** There is no payment gateway: "Add funds" is a simulated
top-up from the platform account, and the ledger records value only.

Not included: email ownership verification (removed on request; the domain
check is the access control), real payments, upload scanning, and per-IP rate
limiting.

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12+, FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2, pytest |
| Database | PostgreSQL 15+ |
| Frontend | React 18, TypeScript, Vite, React Router |
| Auth | Server-side sessions in an HttpOnly cookie, bcrypt passwords |
| UI | Framer Motion for page, list and dialog animation |

## Getting started

Prerequisites: Python 3.12+, Node 20+, and PostgreSQL 15+ (or Docker).

### Database

Either point `DATABASE_URL` at an existing PostgreSQL 15+ instance, or start the
bundled development one:

```bash
docker compose up -d db          # postgres on localhost:5434, user/password campusgig
```

With the container, use:

```
DATABASE_URL=postgresql+psycopg://campusgig:campusgig@localhost:5434/campusgig
```

### Backend

```bash
cd code/backend
python -m venv .venv
.venv/Scripts/activate           # Windows;  source .venv/bin/activate on macOS/Linux
pip install -e ".[dev]"
cp .env.example .env             # then fill in real values
python -m alembic upgrade head
python -m app.seeds.seed_gigs    # optional, safe local demo data
python -m uvicorn app.main:app --reload --port 8000
```

API docs at http://localhost:8000/docs.

### Demo data

With the local Docker database running and the development `.env` pointing to
`campusgig` on `localhost:5434`, run the seeder from `backend`:

```bash
python -m app.seeds.seed_gigs
```

On first run, it securely prompts for a password and confirmation for the four
fictional `@thapar.edu` demo accounts. Newly created accounts share that
password; it is hashed through the normal registration service and is never
printed or saved by the seeder. Keep the chosen password securely. Reruns do not
change existing account passwords. The seeder refuses non-development or
non-local database targets, adds only missing records, and can be run again
without duplicating its clearly marked demo gigs or applications.

Demo login emails:

- `demo.poster@thapar.edu`
- `demo.applicant1@thapar.edu`
- `demo.applicant2@thapar.edu`
- `demo.applicant3@thapar.edu`

On its first run the seeder also tops up the demo poster's wallet with a
simulated Rs 50,000 so the scripted awards can move funds into escrow.

Use the password chosen at the first seed run. If it is lost, use an existing
account password or update the password through a secure administrative
process; rerunning the seeder intentionally will not reset it.

### Frontend

```bash
cd code/frontend
npm install
cp .env.example .env
npm run dev                      # http://localhost:5173
```

### Tests

```bash
# backend - creates and migrates a separate <db>_test database on first run
cd code/backend
.venv/bin/python -m pytest -q

# frontend
cd code/frontend
npm run typecheck && npm run lint && npm test && npm run build
```

On Windows machines where Smart App Control blocks unsigned Python extension
DLLs (SQLAlchemy, pydantic-core, psycopg), run the backend suite inside a
container against the same database instead, using
`host.docker.internal:5434` in `DATABASE_URL`.

`tests/conftest.py` creates the `<db>_test` database if missing and applies the
real Alembic migrations, so schema drift is caught by the suite.

## Environment variables

Full list with placeholder values lives in `code/backend/.env.example` and
`code/frontend/.env.example`. Never commit a real `.env`.

| Variable | Where | Purpose |
|---|---|---|
| `DATABASE_URL` | backend | PostgreSQL connection string |
| `AUTH_SECRET` | backend | Signs session material |
| `ENVIRONMENT` | backend | `development` / `production`; controls the `Secure` cookie flag |
| `FRONTEND_URL` | backend | CORS allowlist origin |
| `SESSION_TTL_MINUTES` | backend | Session lifetime |
| `MEDIA_ROOT` | backend | Directory for uploaded avatars and resumes (default `media`) |
| `MAX_AVATAR_BYTES`, `MAX_RESUME_BYTES` | backend | Upload size caps (2 MB / 5 MB) |
| `DELIVERABLE_ROOT` | backend | Private folder for deliverables, reached only through signed URLs (default `deliverables`) |
| `MAX_DELIVERABLE_BYTES`, `SIGNED_URL_TTL_SECONDS` | backend | Deliverable size cap (25 MB) and signed-link lifetime (300 s) |
| `CONFIRMATION_WINDOW_HOURS`, `MAX_REVISIONS` | backend | Review window before automatic release (72 h) and revision limit (2) |
| `SWEEPER_ENABLED`, `SWEEPER_INTERVAL_SECONDS` | backend | Background timeout sweeper (on, every 60 s) |
| `SWEEPER_ON_REQUEST`, `CRON_SECRET` | backend | Serverless: sweep from requests at most once per interval; bearer secret for `/api/v1/internal/sweep` |
| `STORAGE_BACKEND` | backend | `local` (disk, default) or `database` (`stored_files`, for serverless) |
| `DATABASE_POOL` | backend | `default`, or `null` for a connection per request behind a pooler |
| `LOGIN_MAX_FAILURES`, `LOGIN_LOCKOUT_MINUTES` | backend | Login lockout policy |
| `VITE_API_BASE_URL` | frontend | Backend base URL, no trailing slash; empty means same origin (production) |
| `TEST_DATABASE_URL` | backend | Optional. Overrides the `<db>_test` default used by pytest |

## Deployment (Vercel + Neon)

Production runs at https://campusgig-jade.vercel.app from the Vercel project
`campusgig`. `vercel.json` builds the SPA and serves the FastAPI app as one
Python function (`api/index.py`) on the same origin, for `/api/*`, `/media/*`,
`/health` and `/docs`. The database is Neon PostgreSQL from the Vercel
Marketplace, which injects `DATABASE_URL` (pooled) and `DATABASE_URL_UNPOOLED`.

Production environment (set in Vercel, never committed): `ENVIRONMENT=production`,
`AUTH_SECRET`, `CRON_SECRET`, `FRONTEND_URL`, `STORAGE_BACKEND=database`,
`DATABASE_POOL=null`, `SWEEPER_ENABLED=false`, `SWEEPER_ON_REQUEST=true`,
`MAX_RESUME_BYTES=4194304`, `MAX_DELIVERABLE_BYTES=4194304` (Vercel caps a request
body at 4.5 MB).

To release:

```bash
vercel env pull .env.production.local --environment production   # gitignored
cd code/backend
DATABASE_URL=<DATABASE_URL_UNPOOLED from Neon> python -m alembic upgrade head
cd ../.. && vercel deploy --prod
```

Uploaded files live in the database (`stored_files`), so they survive restarts
and redeploys. Vercel Cron calls `/api/v1/internal/sweep` daily and API requests
run a throttled sweep, since serverless functions cannot keep a background thread.

## Reports

- [`project-proposal/`](project-proposal/): the project proposal.
- [`project-report-prototype-stage/`](project-report-prototype-stage/): the mid-semester report.
- [`project-report-final/`](project-report-final/): the final evaluation report
  (`main.pdf`, LaTeX source on the course `tietreport` class).

## Repository layout

```
code/backend/   FastAPI app (api -> services -> repositories -> models), Alembic, tests
code/frontend/  React + TypeScript SPA
docs/           Architecture, project plan, and archived audit reports
assets remain with the frontend that serves them; Compose, README and SRS stay at root.
```

Detailed layout in [ARCHITECTURE.md](docs/ARCHITECTURE.md#b-folder-structure).
