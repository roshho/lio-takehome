# FDE Case Study

Lio Procurement Platform

The setup below is from Lio's original brief. Use the [development guide](../development.md) for this repository's layout and commands.

## The setup

You've been given the Lio Procurement repository as a folder named `lio-procurement-app` alongside [the original case brief](FDE-Case-Study.pdf).

Create your own Git repository from it, create a branch, and implement the tasks below for a customer. When you're done, push it to GitHub and open a pull request against `main`. Treat the description as your hand-off. Explain what you changed, why, and any trade-offs or things you'd do with more time.

Run everything locally with Docker. Copy `.env.example` to `.env`, add your OpenAI API key, then run `docker compose up --build`.

- App — [localhost:3200](http://localhost:3200)
- API and docs — [localhost:7200/docs](http://localhost:7200/docs)

The timebox is **5 hours**. You're not expected to finish everything. Prioritise what delivers the most value and note what you'd do with more time. If anything is unclear, ask.

## The product

Lio is an AI-powered procurement platform. Companies upload vendor-offer PDFs, Lio extracts the details, and each request is tracked through to approval.

- **Multi-tenant** — Each organization is a separate customer company, fully isolated from the others. The database is seeded with several onboarded companies (Walmart, Schaeffler, Siemens, BMW) plus Acme Corp, the customer you'll work with.
- **Roles** — A requester creates requests. A buyer also approves them. An admin does both and manages members, master data, and settings.
- **Master data** — Each organization has its own catalog of suppliers and articles (with negotiated prices).
- **Lifecycle** — A request is created, goes through approval, and moves through status until it is closed.

Sign in to Acme Corp with the password `demo1234` and one of the following accounts.

| Account | Role |
| --- | --- |
| `admin@acme.com` | admin |
| `buyer@acme.com` | buyer |
| `requester@acme.com` | requester |

## Your assignment

Acme Corp's admin sent a list of complaints and requests.

### 1. The PDF extraction isn't reliable

> When my team uploads our vendor quotes, the extracted data is often wrong — fields come out incorrect or empty, and sometimes the upload errors out completely. I've attached the five quotes we've been trying it with so you can see for yourself.

The [five quotes](../../data/quotes/) are included with this brief.

### 2. It doesn't use the prices we negotiated

> People raise requests and go off buying whatever they find. We've negotiated specific prices for specific articles with our suppliers. When someone creates a request, I want the system to suggest the matching articles we already have on catalog, so we actually use those agreements.

### 3. The categorisation doesn't match how we book things

> The commodity groups the system assigns don't match our accounting. For us, cable ties always have to be booked under Electrical Engineering, printer toner under IT Hardware, and small software subscriptions under Office Supplies — not where the system keeps putting them. They're quirks on our side, but they're non-negotiable.

### Bonus — buyers shouldn't have to approve everything

> Requiring a buyer to sign off on every single request wastes too much of their time. Anything below $2,000 shouldn't need approval at all.

Optional.

## Deliverable

**No presentation slides needed**

Your pull request is the complete deliverable. It includes the code and the PR description as your hand-off. Please don't prepare slides or a separate presentation.
