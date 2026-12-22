# Architecture

The [root Makefile](Makefile) runs the app's checks alongside the Dev Kit `minimal` workflow.

- `frontend/` contains the Next.js app and typed HTTP client. The browser calls the FastAPI API at `http://localhost:7200` by default.
- `backend/` contains the FastAPI server, PDF extraction, procurement logic, Alembic migrations, and API tests. The server reads and writes procurement records in PostgreSQL.
- `docker/` contains both Dockerfiles and the service definitions for PostgreSQL, FastAPI, and Next.js. The root `compose.yaml` loads the service definitions so `docker compose` works from the repository root.
- `data/quotes/` contains the five sample vendor PDFs. `docs/starter-files/` contains the supplied briefs and the [implementation starter](docs/starter-files/STARTER.md).
