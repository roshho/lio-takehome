# Lio Procurement App

Upload vendor-offer PDFs, extract the details with AI, and track procurement
requests across your organization.

- **`frontend/`** — Next.js 15, React 19, Tailwind CSS 4
- **`backend/`** — FastAPI, SQLAlchemy, Alembic, JWT auth
- **Database** — PostgreSQL 16

## Prerequisites

- Docker Desktop or Docker Engine with [Docker Compose v2.20 or later](https://github.com/docker/compose/releases/tag/v2.20.0).
- An OpenAI API key for PDF extraction. Demo sign-in and the rest of the app work with an empty key.

## Quick start (Docker)

From the repository root, create `.env` if needed. Set `OPENAI_API_KEY` in that file if you plan to test extraction.

```sh
test -f .env || cp .env.example .env
docker compose up --build
```

| | URL |
| --- | --- |
| App | http://localhost:3200 |
| API + docs | http://localhost:7200 · http://localhost:7200/docs |

Sign in with a demo account — no registration needed (password `demo1234`).
Development happens in the **Acme Corp** organization, which has one of each role:

| Account | Role | Can do |
| --- | --- | --- |
| `admin@acme.com` | admin | everything incl. members & settings |
| `buyer@acme.com` | buyer | approve requests |
| `requester@acme.com` | requester | create & track requests |

Acme requests show **Approval not required** when both the final quoted total
and the subtotal used for approval are below $2,000. Requests that need review
appear in the **Approvals** tab for buyers and admins. Changing procurement
details after a buyer decision sends the request back for review.

Other tenants exist to show the multi-tenant setup — **Walmart, Schaeffler,
Siemens, BMW** — each with an admin at `admin@<company>.com` (same password).
Their data is fully isolated from Acme's.

The organization dashboard records pending invitations. Delivery and
acceptance through the dashboard are unfinished. Use the seeded demo accounts
to try the roles. The app currently assumes one active membership per account.

On startup the backend applies schema migrations and seeds the database (demo
accounts, organizations, commodity groups, suppliers) — both steps are
idempotent, so restarts never duplicate or overwrite anything (your data lives
in the `postgres_data` volume; `docker compose down -v` resets it). The OpenAI
key is only needed for PDF extraction — everything else works without it.

## Run the app outside Docker

Install `uv` and Node.js 22 or later. From the root, install both sets of dependencies and start only PostgreSQL.

```sh
make setup
docker compose up -d --wait db
```

Start FastAPI in one terminal. For local PDF extraction, set `OPENAI_API_KEY` in `backend/.env` using `backend/.env.example` as a template.

```sh
cd backend
.venv/bin/alembic upgrade head
.venv/bin/python -m app.seed
.venv/bin/uvicorn app.main:app --reload --port 7200
```

Start Next.js in a separate terminal from the repository root.

```sh
npm --prefix frontend run dev
```

## Tests

```sh
make verify         # Backend API tests (in-memory SQLite) and frontend type check
make docker-config  # Validate Compose configuration
make build          # Build Next.js
make security       # Gitleaks, Semgrep, and npm audits for frontend and benchmarks
make containers     # Build and scan all Compose images with Docker and Trivy
```

GitHub Actions runs the security checks and image scans in separate jobs. Run
the [Playwright benchmark](../benchmarks/README.md) against a seeded local app.

## Layout

```
backend/            FastAPI server, migrations, and API tests
frontend/           Next.js pages, typed API client, and components
docker/             Service definitions and Dockerfiles
compose.yaml        Compose entry point
data/quotes/        Sample vendor quotes
docs/starter-files/ Case brief and implementation starter
```
