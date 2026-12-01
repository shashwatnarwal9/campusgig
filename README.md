# CampusGig

A gig marketplace for Thapar Institute students. Students post small paid tasks,
other students apply and do the work, and payment is held in escrow until the
work is accepted. Only `@thapar.edu` email addresses can sign up.

**Live:** https://campusgig-jade.vercel.app &nbsp;·&nbsp; **Status:** milestones 1–8 complete and deployed

| Document | What's in it |
|---|---|
| [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md) | Milestones and scope |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design and folder structure |
| [CampusGigSRSv3.pdf](CampusGigSRSv3.pdf) | Software requirements specification |

## Contents

1. [How it works](#1-how-it-works)
2. [Pages](#2-pages)
3. [Wallet, escrow and payments](#3-wallet-escrow-and-payments)
4. [Tech stack](#4-tech-stack)
5. [Run it locally](#5-run-it-locally)
6. [Run the tests](#6-run-the-tests)
7. [Configuration](#7-configuration)
8. [Deploy to production](#8-deploy-to-production)
9. [Limitations](#9-limitations)
10. [Repository layout](#10-repository-layout)

---

## 1. How it works

```
Post gig ──► Apply / bid ──► Award ──► Deliver ──► Confirm ──► Rate
                              │                      │
                       money moves into        money is paid
                       escrow                  to the worker
```

1. **Sign up** with a `@thapar.edu` email and log in. There is no email
   verification step: the domain check is the access control.
2. **Post a gig** with a title, scope, category, pay, expected duration and
   deadline. You can edit or withdraw it until it is awarded.
3. **Apply** with a message, at the listed pay or with your own bid. The poster
   can counter-offer. Applicants can withdraw a pending application.
4. **Award.** When the poster accepts an applicant, the agreed price moves from
   the poster's wallet into escrow and a **contract** is created. The other
   applicants are declined automatically. The award is refused if the wallet
   doesn't have enough money.
5. **Deliver.** The worker uploads the deliverable. The browser sends the file's
   SHA-256 hash and the server checks it against the stored file.
6. **Review.** The poster then does one of three things:
   - **confirms**, and escrow is paid to the worker;
   - **asks for a revision**, up to `MAX_REVISIONS` times;
   - **raises a dispute**. The worker can raise one too.
7. **Timeouts.** A background sweeper pays the worker automatically if the poster
   doesn't respond within `CONFIRMATION_WINDOW_HOURS`. It opens a dispute if the
   deadline passes with nothing delivered.
8. **Disputes.** An administrator reviews the evidence timeline, checks each
   file's hash, and rules for the worker, for the poster, or a split. An
   administrator can never rule on their own contract.
9. **Rate.** Once a contract settles, each side rates the other once (1–5, with
   an optional comment). Reputation is recalculated from settled contracts each
   time it is shown.

## 2. Pages

| Page | Who | What it does |
|---|---|---|
| **Gigs** `/gigs` | Everyone | Platform figures, then open gigs with search, filters, sorting and pagination. Post a gig from here. |
| **My Gigs** `/my-gigs` | Everyone | Gigs you posted, in any state. |
| **Applied** `/applied` | Everyone | Gigs you applied for, filterable by status, with totals for earnings, work in progress and pending replies. |
| **Contracts** `/contracts` | Everyone | Contracts where you are the poster or the worker: frozen terms, status history and the amount in escrow. |
| **Wallet** `/wallet` | Everyone | Available and escrowed balances, a statement, and **Add funds**. |
| **Profile** `/profile` | Everyone | Profile picture, resume (PDF), a short bio, and your signup details. |
| **Admin** `/admin` | Admins | Platform statistics, ledger reconciliation, user roles (`/admin/users`) and the audit log (`/admin/audit`). |
| **Disputes** `/admin/disputes` | Admins | The dispute queue, each case's evidence and the ruling form. |

A gig's detail page shows the apply form, or the list of applicants if the gig
is yours.

**Administrators** can take down prohibited gigs and run a **reconciliation
report** that checks every balance against what the contracts require. They also
grant or revoke admin rights. Every money movement and admin action goes into
an append-only **audit log**.

## 3. Wallet, escrow and payments

Every student has two accounts on a double-entry ledger:

| Account | Holds |
|---|---|
| **Available** | Money you can spend on awarding gigs |
| **Held (escrow)** | Money locked for contracts you awarded, until they settle |

Money-moving requests carry an `Idempotency-Key` header, so a retried request
returns the first result instead of moving money twice.

**Add funds** works in one of two modes, chosen by configuration:

| Mode | When | What happens |
|---|---|---|
| **Razorpay** | `RAZORPAY_KEY_ID` is set | Razorpay Checkout opens. The student pays by UPI QR, UPI app or card. The wallet is credited once Razorpay confirms the payment. |
| **Simulated** | `RAZORPAY_KEY_ID` is empty | The amount is added straight away and no real money moves. Used for development and tests. |

How a Razorpay payment is credited:

1. The server creates a Razorpay order for the amount.
2. The student pays in Checkout.
3. The page asks the server to confirm, and the server checks the order with Razorpay.
4. If the tab closes before step 3, Razorpay's `order.paid` webhook credits the payment instead.

Each order is credited **exactly once**, for the amount Razorpay says was paid.
The amount the browser reports is never trusted. While Razorpay is on, the
simulated top-up is switched off.

## 4. Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 |
| Database | PostgreSQL 15+ (Neon in production) |
| Frontend | React 18, TypeScript, Vite, React Router, Framer Motion |
| Auth | Server-side sessions in an HttpOnly cookie, bcrypt passwords |
| Payments | Razorpay Orders API + Checkout (optional) |
| Hosting | Vercel (frontend and API on one origin) |
| Tests | pytest, Vitest, Testing Library |

## 5. Run it locally

**You need:** Python 3.12+, Node 20+, and PostgreSQL 15+ (or Docker).

### Step 1: Database

Start the bundled PostgreSQL container:

```bash
docker compose up -d db        # localhost:5434, user and password: campusgig
```

Or point `DATABASE_URL` at any PostgreSQL 15+ server. With the container, use:

```
DATABASE_URL=postgresql+psycopg://campusgig:campusgig@localhost:5434/campusgig
```

### Step 2: Backend

```bash
cd code/backend
python -m venv .venv
.venv/Scripts/activate         # Windows. macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env           # then fill in DATABASE_URL and AUTH_SECRET
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```

The API runs at http://localhost:8000, with interactive docs at http://localhost:8000/docs.

The backend reads `.env` only at startup. Restart it after changing `.env`.

### Step 3: Frontend

```bash
cd code/frontend
npm install
cp .env.example .env           # VITE_API_BASE_URL=http://localhost:8000
npm run dev
```

Open http://localhost:5173.

### Step 4 (optional): Demo data

Two seeders fill the **local** database. Both refuse any database that isn't
local development, and you can rerun them safely because they only add what's
missing.

| Command (from `code/backend`) | Adds |
|---|---|
| `python -m app.seeds.seed_gigs` | 4 demo accounts (`demo.poster@thapar.edu`, `demo.applicant1`–`3@thapar.edu`), demo gigs and applications, and a simulated ₹50,000 in the poster's wallet |
| `python -m app.seeds.seed_campus` | 12 fictional students, 16 gigs, applications, 2 live contracts, and a simulated ₹20,000 per new account |

On the first run you choose one password for all new accounts. Set it with
`SEED_PASSWORD` or type it at the prompt. The password is never printed or
saved, and rerunning doesn't reset it, so keep it somewhere safe.

### Step 5 (optional): Real payments with Razorpay

Without this step, **Add funds** stays simulated.

1. Sign up at [dashboard.razorpay.com](https://dashboard.razorpay.com). This
   needs a PAN; a personal PAN works for an individual.
2. Switch to **Test Mode** and go to **Account & Settings → API Keys → Generate Key**.
3. Add both values to `code/backend/.env` and restart the backend:
   ```
   RAZORPAY_KEY_ID=rzp_test_...
   RAZORPAY_KEY_SECRET=...
   ```
4. On the Wallet page, add ₹500 and pay with a test method:
   - **UPI ID:** `success@razorpay`
   - **Card:** `4111 1111 1111 1111`, any future expiry, any CVV

The webhook isn't needed locally because Razorpay can't reach `localhost`.

### Step 6 (optional): First administrator

Signup can't create administrators. Make the first one from `code/backend`:

```bash
python -m app.scripts.make_admin someone@thapar.edu
```

After that the script refuses to run without `--force`. Manage further admins
from **Admin → Users**, so every change is made by an admin and audited.

Locally the sweeper runs inside the API process. To run a single pass by hand:
`python -m app.jobs.sweeper --once`.

## 6. Run the tests

```bash
# Backend: creates and migrates a separate <db>_test database on first run
cd code/backend
.venv/Scripts/python -m pytest -q        # macOS/Linux: .venv/bin/python

# Frontend
cd code/frontend
npm run typecheck && npm run lint && npm test && npm run build
```

The backend suite applies the real Alembic migrations, so schema drift is
caught. Payment tests use a fake Razorpay and never call the real API.

> **Windows tip:** if Smart App Control blocks Python extension DLLs
> (SQLAlchemy, pydantic-core, psycopg), run the backend tests in a container with
> `host.docker.internal:5434` in `DATABASE_URL`.

## 7. Configuration

Placeholder values for every variable are in `code/backend/.env.example` and
`code/frontend/.env.example`. **Never commit a real `.env`.**

**Core**

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `AUTH_SECRET` | Signs session material |
| `ENVIRONMENT` | `development` or `production` (controls the `Secure` cookie flag) |
| `FRONTEND_URL` | Origin allowed by CORS |
| `SESSION_TTL_MINUTES` | Session lifetime |
| `LOGIN_MAX_FAILURES`, `LOGIN_LOCKOUT_MINUTES` | Login lockout policy |
| `TEST_DATABASE_URL` | Optional. Overrides the `<db>_test` database pytest uses |

**Uploads and storage**

| Variable | Purpose |
|---|---|
| `STORAGE_BACKEND` | `local` (disk, default) or `database` (for serverless) |
| `MEDIA_ROOT` | Folder for avatars and resumes (default `media`) |
| `DELIVERABLE_ROOT` | Private folder for deliverables, reached only through signed links (default `deliverables`) |
| `MAX_AVATAR_BYTES`, `MAX_RESUME_BYTES` | Size limits (2 MB / 5 MB) |
| `MAX_DELIVERABLE_BYTES`, `SIGNED_URL_TTL_SECONDS` | Deliverable size limit (25 MB) and signed-link lifetime (300 s) |

**Contracts and the sweeper**

| Variable | Purpose |
|---|---|
| `CONFIRMATION_WINDOW_HOURS` | Review window before automatic payment (72 h) |
| `MAX_REVISIONS` | Revision limit (2) |
| `SWEEPER_ENABLED`, `SWEEPER_INTERVAL_SECONDS` | Background sweeper (on, every 60 s) |
| `SWEEPER_ON_REQUEST`, `CRON_SECRET` | Serverless: sweep during requests at most once per interval; bearer secret for `/api/v1/internal/sweep` |
| `DATABASE_POOL` | `default`, or `null` for one connection per request behind a pooler |

**Payments (optional)**

| Variable | Purpose |
|---|---|
| `RAZORPAY_KEY_ID` | Turns on real payments. Leave empty for simulated top-ups |
| `RAZORPAY_KEY_SECRET` | Server-side API secret. Never sent to the browser |
| `RAZORPAY_WEBHOOK_SECRET` | Verifies Razorpay's `order.paid` webhook |

**Frontend**

| Variable | Purpose |
|---|---|
| `VITE_API_BASE_URL` | Backend URL, no trailing slash. Leave empty in production (same origin) |

## 8. Deploy to production

Production runs on **Vercel** (project `campusgig`) with **Neon PostgreSQL** from
the Vercel Marketplace.

- `vercel.json` builds the frontend and serves the FastAPI app as a single Python
  function (`api/index.py`) on the same domain, for `/api/*`, `/media/*`,
  `/health` and `/docs`.
- Neon provides `DATABASE_URL` (pooled) and `DATABASE_URL_UNPOOLED`.

### Environment variables in Vercel

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `AUTH_SECRET`, `CRON_SECRET`, `FRONTEND_URL` | Your values |
| `STORAGE_BACKEND` | `database` |
| `DATABASE_POOL` | `null` |
| `SWEEPER_ENABLED` / `SWEEPER_ON_REQUEST` | `false` / `true` |
| `MAX_RESUME_BYTES`, `MAX_DELIVERABLE_BYTES` | `4194304` (Vercel limits request bodies to 4.5 MB) |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | Optional, to turn on real payments |

### Release

```bash
vercel env pull .env.production.local --environment production   # gitignored
cd code/backend
DATABASE_URL=<DATABASE_URL_UNPOOLED from Neon> python -m alembic upgrade head
cd ../.. && vercel deploy --prod
```

### Razorpay webhook

In the Razorpay Dashboard, go to **Account & Settings → Webhooks → Add New Webhook**:

- **URL:** `https://campusgig-jade.vercel.app/api/v1/wallet/payments/webhook`
- **Event:** `order.paid`
- **Secret:** the same value as `RAZORPAY_WEBHOOK_SECRET`

Test Mode and Live Mode have separate keys and separate webhooks. Taking real
money needs Razorpay account activation (KYC, bank account, and a website with
terms, privacy, refund and contact pages).

### Serverless notes

- Uploaded files are stored in the database (`stored_files`), so they survive
  restarts and redeploys.
- Serverless functions can't keep a background thread, so Vercel Cron calls
  `/api/v1/internal/sweep` daily and API requests also run a throttled sweep.

## 9. Limitations

- **No email ownership check.** Anyone who types a `@thapar.edu` address can sign
  up; only the domain is checked.
- **No withdrawals.** Money can come into wallets but there's no payout to a
  bank account. If an account is deleted after paying, the refund has to be done
  by hand.
- **No upload scanning** for malware.
- **No per-IP rate limiting.** Only login attempts are limited, per account.

## 10. Repository layout

```
code/backend/    FastAPI app (api → services → repositories → models), Alembic migrations, tests
code/frontend/   React + TypeScript single-page app
api/             Vercel entry point for the backend
docs/            Architecture, project plan, archived audit reports
project-*/       Proposal, mid-semester report and final report
```

More detail is in [ARCHITECTURE.md](docs/ARCHITECTURE.md#b-folder-structure).

### Reports

- [`project-proposal/`](project-proposal/): the project proposal
- [`project-report-prototype-stage/`](project-report-prototype-stage/): the mid-semester report
- [`project-report-final/`](project-report-final/): the final report (`main.pdf`, LaTeX source using the course `tietreport` class)
