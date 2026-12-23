# Procurement API reference

For frontend work, import the operation from [`@/lib/api`](../../frontend/src/lib/api/index.ts). For scripts and tools, use [`openapi.json`](openapi.json) as the machine-readable contract and set the base URL to `http://localhost:7200` for local calls. The snapshot contains the same schema that [Swagger UI](http://localhost:7200/docs) loads from [`/openapi.json`](http://localhost:7200/openapi.json).

## Find an existing operation

| Task | HTTP operations | Frontend client |
| --- | --- | --- |
| Check API health | `GET /health` | — |
| Sign up, sign in, or get the current user | `POST /auth/signup`, `POST /auth/signin`, `GET /auth/me` | `auth.signUp`, `auth.signIn`, `auth.me` |
| List or create requests | `GET` or `POST /requests` | `requests.list`, `requests.create` |
| Read, edit, or delete a request | `GET`, `PUT`, or `DELETE /requests/{request_id}` | `requests.get`, `requests.update`, `requests.delete` |
| Change request status or decide approval | `PATCH /requests/{request_id}/status`, `PATCH /requests/{request_id}/approval` | `requests.updateStatus`, `requests.decideApproval` |
| Read request activity | `GET /requests/{request_id}/activity` | `requests.getActivity` |
| Read or attach the original PDF | `GET` or `PUT /requests/{request_id}/document` | `requests.documentUrl`, `requests.uploadDocument` |
| Create an organization or read the active organization | `POST /organizations`, `GET /organizations/me` | `organizations.create`, `organizations.getMine` |
| Read members and pending invites | `GET /organizations/me/members` | `organizations.getMembers` |
| Create, cancel, or accept an invite | `POST /organizations/me/invites`, `DELETE /organizations/me/invites/{invite_id}`, `POST /organizations/invites/accept` | `organizations.invite`, `organizations.cancelInvite`, `organizations.acceptInvite` |
| Read or update organization settings (required fields, approval threshold, commodity rules) | `GET` or `PATCH /organizations/me/settings` | `organizations.getSettings`, `organizations.updateSettings` |
| List commodity groups | `GET /commodity-groups` | `commodityGroups.list` |
| Search or count suppliers | `GET /suppliers`, `GET /suppliers/count` | `suppliers.list`, `suppliers.count` |
| Search or count articles | `GET /articles`, `GET /articles/count` | `articles.list`, `articles.count` |
| Suggest negotiated catalog articles for an order line | `GET /articles?suggest=<text>&vendor=<name>` (article numbers, required specs, semantic ranking; `limited` is true without embeddings) | `articles.list({ suggest, vendor })` |
| Parse a PDF or extract structured vendor data | `POST /pdf/parse`, `POST /extraction` | `pdf.parse`, `extraction.extract` |

Query the snapshot from the repository root to load only the operation or schema you need.

```sh
jq '.paths["/requests"].post' docs/agents/openapi.json
jq '.components.schemas.RequestCreate' docs/agents/openapi.json
```

## Reuse the existing implementation

- **Frontend transport.** The client methods handle request shapes and return types. For an operation without a wrapper, use [`apiFetch` or `apiFetchObjectUrl`](../../frontend/src/lib/api/client.ts) for bearer auth, error handling, JSON, multipart uploads, and PDF responses.
- **Authentication and permissions.** `GET /health` and sign-up and sign-in are public. For other operations, use `Authorization: Bearer <access_token>` from sign-in or sign-up. Organization members can view requests in their organization. The requester who created a request, a buyer, or an admin can edit it, change its status, or attach its PDF. Approval decisions and deletion of requests with prior buyer approval require a buyer or admin. Invite creation and cancellation and settings updates require an admin. See [role dependencies](../../backend/app/core/deps.py) and [demo accounts](../development.md#quick-start-docker).
- **Request payloads.** Read the OpenAPI schema for the operation you are calling. Creation uses `titleShortDescription`, updates use `title`, and responses use snake_case. Organization settings can require `vatId` or `department` when creating or editing requests, set an `approval_threshold` below which requests need no buyer approval, list `commodity_rules` that book matching quotes under a commodity group, and list `commodity_examples`, known bookings that lines are matched to by embedding similarity when no rule fires. `PATCH /organizations/me/settings` changes only the keys you send. See [request schemas](../../backend/app/schemas/requests.py) and [request handlers](../../backend/app/routers/requests.py).
- **Approval policy.** Send the final quoted total after adjustments as `totalCost`. The server checks the larger of that total and the line subtotal against the organization's threshold. The subtotal uses the greater of the computed and quoted value for each line and counts discount lines as zero for approval. An Acme request below $2,000 on both totals can skip approval. Changing the vendor, tax ID, department, commodity group, total, order lines, or original quote after a buyer decision sends the request back for review. The approval endpoint accepts `approved` and `rejected` for pending requests. See request activity for approval policy changes and invalidated decisions.
- **Vendor-offer workflow.** Call `pdf.parse(file)` to get text, then `extraction.extract(text)` to get structured data and a commodity group. Check `success` and `missingFields` in the response. After review, create the request and attach the original PDF with `requests.uploadDocument`. Both uploads use multipart field `file`. Document downloads return binary `application/pdf`, which `requests.documentUrl` turns into an object URL. See the [new request page](../../frontend/src/app/dashboard/new-request/page.tsx) for the complete workflow.
- **Backend reuse.** Use [`extract_text(pdf_bytes)`](../../backend/app/services/pdf.py) for PDF text and [`extract_vendor_data(pdf_text, db)`](../../backend/app/services/extraction.py) for extraction and classification. The extraction service uses `OPENAI_API_KEY` on the backend. For route behavior beyond the schema, check the [routers](../../backend/app/routers/) and [API tests](../../backend/tests/test_smoke.py).

## Refresh the snapshot

After changing the HTTP contract, regenerate the snapshot from FastAPI. After [setting up backend dependencies](../development.md#run-the-app-outside-docker), run this from the repository root. It works with the API server and database stopped.

```sh
(
  cd backend &&
  .venv/bin/python - <<'PY'
import json
from pathlib import Path

from app.main import app

schema = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
Path("../docs/agents/openapi.json").write_text(schema, encoding="utf-8")
PY
)
```
