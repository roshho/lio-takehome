<img src="assets/icon.svg" width="64" height="64" alt="">

# Lio take-home

Acme Corp can turn vendor quotes into procurement requests, compare quoted prices with negotiated catalog prices, and route requests for approval using its own booking and approval rules.

## Start the demo

Use Docker Desktop or Docker Engine with Compose v2.20 or later. From the folder containing `compose.yaml` in the Git checkout or unpacked ZIP, run the following. The stack uses ports `3200`, `7200`, and `5432`.

```sh
test -f .env || cp .env.example .env
docker compose up --build --detach --wait
```

Open the app on port `3200` and sign in as `requester@acme.com` with password `demo1234`. The startup command migrates PostgreSQL and seeds the Acme accounts and catalog. [App](http://localhost:3200) · [API docs](http://localhost:7200/docs)

For PDF extraction and semantic matching, set `OPENAI_API_KEY` in the root `.env` using the key supplied with the case, then rerun the startup command. The default models are `gpt-4.1-mini` for extraction and `text-embedding-3-small` for matching. Manual requests, basic catalog matching, and buyer approvals work with the key left blank. [Case instructions and key location](instructions.md)

## Try the case workflows

| Workflow | What to try |
| --- | --- |
| PDF extraction | In **New Request**, upload `QT-4120-Cust-14918.pdf`. Confirm Greenmantle Moss Studio and a **$1,686.14** total. The quote includes an optional $430 vertical logo. The warning should appear and the optional logo should be excluded from the priced lines. [Sample vendor quotes](data/quotes/) |
| Negotiated price | In **New Request**, set the vendor to `Hudson Systems Inc.` and add an order line with description `Docking station USB-C, dual 4K`. The suggestions below the line should show `HUD-00001` at **$314.00** per unit. |
| Acme booking rules | Run the Playwright `@commodity` checks to upload three sample purchases and verify the saved group for each one. Nylon cable ties go to **Electrical Engineering**, black printer toner to **IT Hardware**, and a small software subscription to **Office Supplies**. [Benchmark guide](benchmarks/README.md) |
| Approval threshold | Create a manual request with one line and no quote adjustment. At **$1,999.99** it shows **Approval not required**. At **$2,000.00** it shows **Pending**. Sign in as `buyer@acme.com` with password `demo1234` to approve the pending request from **Approvals**. |

## Run the checks

With the demo running, use Node.js 22+ with npm to run the browser checks from the repository root. The first test command covers sign-in, manual requests, the negotiated-price example, and approval boundaries with a blank OpenAI key. Use the second command for the full suite after configuring OpenAI.

```sh
npm --prefix benchmarks ci
npm exec --prefix benchmarks -- playwright install chromium
LIO_BENCHMARK_BONUS=1 npm --prefix benchmarks test -- --grep '@smoke|@catalog|@bonus'
LIO_BENCHMARK_BONUS=1 npm --prefix benchmarks test
```

Run `npm --prefix benchmarks run report` to open the latest HTML report. See the benchmark guide for Linux browser dependencies and individual feature checks. [Benchmark guide](benchmarks/README.md)

With `make`, `uv`, and Node.js 22+ installed, run `make setup` followed by `make test typecheck` from either the checkout or ZIP. The backend tests skip live OpenAI and PostgreSQL cases when those services are unavailable. From a Git checkout, `make verify` also runs the Dev Kit checks. [Development and verification guide](docs/development.md#tests)

Run `docker compose down` to stop the demo and keep its data. If startup fails, use `docker compose ps` and `docker compose logs --tail=100 backend` to inspect the stack.

## Project references

- [Case brief](docs/starter-files/FDE-Case-Study.md)
- [Implementation starter](docs/starter-files/STARTER.md)
- [Case study notes](docs/case-study-summary.md)
- [API reference](docs/agents/api.md)
