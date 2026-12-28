# Lio take-home: what was done, what went wrong, how it was fixed

The implementation map links the case decisions to the code and checks that cover them. The timeline below records how the decisions were reached and preserves the results from the earlier PRs.

## Current implementation

| Decision | Where it is implemented | Benchmark or verification |
| --- | --- | --- |
| Preserve PDF layout, then extract with `gpt-4.1-mini` at temperature 0. Use the printed grand total when unambiguous and reconcile optional lines against the printed item subtotal. | [PDF upload route](../backend/app/routers/pdf.py), [layout parser](../backend/app/services/pdf.py), [model setting](../backend/app/core/config.py), [prompt and reconciliation](../backend/app/services/extraction.py), [upload and quote edits in New Request](../frontend/src/app/dashboard/new-request/page.tsx) | [Transcription runner](../benchmarks/transcription.mjs), [model comparison](../benchmarks/extraction-model-comparison.md), [five PDF uploads and quote edits](../benchmarks/extraction.spec.mjs) |
| Show Acme's negotiated catalog prices alongside the quote. Filter by explicit specs, rank vendor matches first, and fall back to word matching when embeddings are unavailable. | [Tenant-scoped article endpoint](../backend/app/routers/articles.py), [catalog search and embeddings](../backend/app/services/article_search.py), [suggestion panel](../frontend/src/app/dashboard/new-request/CatalogSuggestions.tsx) | [Catalog suggestions](../benchmarks/catalog-suggestions.spec.mjs) and [manual/PDF catalog variants](../benchmarks/procurement.spec.mjs) |
| Apply organization booking rules first, then match known bookings at cosine similarity 0.55 or higher, then keep the extraction model's choice. For Acme, the small software subscription case uses a $2,000 cutoff pending confirmation. | [Rule and example matching](../backend/app/services/commodity_rules.py), [extraction call site](../backend/app/services/extraction.py#L229), [Acme defaults](../backend/app/data/acme_commodity_rules.py), [settings update](../backend/app/routers/organizations.py#L93) | [Acme classifications and Walmart starter controls](../benchmarks/procurement.spec.mjs), [booking-example tests](../backend/tests/test_booking_examples.py) |
| Waive Acme buyer approval only if the final quoted total and the approval subtotal are both below $2,000. A change to procurement details or a replacement PDF after a decision requires a fresh decision. | [Approval policy and invalidation](../backend/app/routers/requests.py#L131), [PDF replacement](../backend/app/routers/requests.py#L432), [buyer queue](../frontend/src/app/dashboard/approvals/page.tsx) | [Approval boundary cases](../benchmarks/procurement.spec.mjs), [API approval and edit tests](../backend/tests/test_smoke.py#L956) |
| Keep fractional quantities through create and edit. Guard the create form against double submission. | [Create form](../frontend/src/app/dashboard/new-request/page.tsx#L158), [edit form](../frontend/src/app/dashboard/requests/%5Bid%5D/page.tsx#L134), [request schema](../backend/app/schemas/requests.py), [server rounding](../backend/app/routers/requests.py#L192) | [Fractional quantity and double-click regression](../benchmarks/procurement.spec.mjs#L21) |

### Follow-up changes after PR #3

- `abc9dae` tightened request editing permissions, PDF size checks, and approval recalculation. Extraction and embedding lookups release their database read transactions before calling OpenAI. CI now runs npm audits and image scans. [Request permissions](../backend/app/routers/requests.py#L80), [PDF size check](../backend/app/routers/pdf.py), [embedding transaction](../backend/app/services/article_search.py#L116), [CI workflow](../.github/workflows/verification.yml)
- `d774aa6` logs the OpenAI status code and request ID on provider failures and shows a generic error in the app. `9ffab0f` gives the extraction call 90 seconds with zero SDK retries. [Extraction call and error handling](../backend/app/services/extraction.py#L186), [timeout and safe logging tests](../backend/tests/test_smoke.py#L531)
- `8a694d4` documents the Git and ZIP startup path. Compose waits for PostgreSQL over TCP, then for the API health endpoint, and finally for the frontend sign-in page. The backend runs migrations and seeds demo data before it starts serving requests. [Reviewer quick start](../README.md#start-the-demo), [Compose health checks](../docker/compose.yaml), [backend startup](../docker/backend.Dockerfile#L20)

### Latest benchmark results

Run on December 23, 2026 against `8a694d4` using the local Docker demo with its existing seeded PostgreSQL volume, Chrome, and live OpenAI calls. The browser suite uses the saved Walmart starter baseline. [Benchmark commands](../benchmarks/README.md)

| Check | Result | Local output |
| --- | --- | --- |
| Full Playwright suite with approvals enabled | 27/27 passed in 2m 30s, including the new double-click and fractional quantity regression. All five vendor PDFs, quote edits, catalog suggestions, Acme bookings, Walmart controls, and the three approval boundaries passed. | `artifacts/benchmark-8a694d4/report/index.html` |
| Walmart classifications against the saved starter baseline | 3/3 matched for cable ties, toner, and software subscriptions. | `artifacts/benchmark-8a694d4/report/index.html` |
| PDF-input catalog variant | 2/2 passed. Acme saw the $314 negotiated price and Walmart did not see the Acme article. | `artifacts/benchmark-8a694d4-pdf-catalog/report/index.html` |
| PDF transcription | All four engines found 43/43 evidence values. Aligned priced rows were 10/10 for pypdf layout and Poppler layout, 6/10 for Tesseract, and 2/10 for plain pypdf. | `artifacts/transcription-benchmark.json` |
| Direct extraction with the default model, one run per quote | 4/5 passed. OF2312380 omitted the $350 acrylic logo line. | `artifacts/extraction-current-8a694d4.log` |
| Acme browser recheck of OF2312380 | 3/3 passed. Each run retained the $350 acrylic logo line. | `artifacts/benchmark-8a694d4-of2312380/report/index.html` |
| `make verify` | Passed. Frontend type checking and all 81 backend tests passed, including the live embedding and PostgreSQL migration tests. | [Make targets](../Makefile) |

The direct extraction scorer uses an in-memory database and calls the service without organization settings. The browser uses the Acme settings through the extraction route. [Direct scorer](../backend/scripts/compare_extraction.py), [extraction route](../backend/app/routers/extraction.py)

## Original delivery timeline

PR #2 merged at `6f65db5` with 54 passing backend tests and 26/26 Playwright checks. PR #3, which added embedding-based Acme bookings, merged at `2ed2fa3` with 77 passing backend tests and 26/26 Playwright checks. Parts 1 to 7 cover verification and submission. [Part 8](#part-8-catalog-suggestions-container-security-and-final-verification-the-catalog-thread) covers the catalog work and the two merges.

---

## 1. The case and the plan

Lio's brief for customer Acme Corp had three required items and one optional bonus:

1. Reliable PDF extraction of vendor quotes.
2. Catalog suggestions that show negotiated prices when creating a request.
3. Acme's commodity group rules: cable ties go to Electrical Engineering, printer toner to IT Hardware, small software subscriptions to Office Supplies.
4. Bonus: skip buyer approval for requests below $2,000.

**Division of work.** One thread did catalog suggestions. One did PDF transcription and categories. This thread took verification, submission and the approval bonus, which I recommended and you approved.

---

## 2. Timeline: problems, attempts, final solutions

### 2.1 Approval bonus (under $2,000)

**Decisions (agreed up front):**
- **Scope:** Acme only, because the brief describes Acme's process.
- **Amount:** the final request total including freight, charges and discounts, at cent precision. Exactly $2,000.00 still needs approval.
- **Status:** a new `not_required` status ("Approval not required"). It is not `approved`, and no buyer is attributed.
- **Approval attempts:** approving a waived request returns 409.
- **Concurrency:** row locking on update and approve.
- **Activity log:** a policy event with no actor.

**Review of my own validation extras:**

| Item | Verdict |
|---|---|
| Rounding to cents before comparing | Kept (stops $1,999.996 being waived and stored as $2,000.00) |
| Row locks | Kept (untested, since the tests run on SQLite) |
| `allow_inf_nan=False` | My spec's reason was wrong: `NaN < 2000` is false, so NaN lands on pending anyway |
| **Negative totals** | **The real bypass.** A negative total is under $2,000, so it was waived. Fixed with `ge=0` |
| Required-fields refactor | Unnecessary churn, reverted |

**Original limit:** the first policy used the client-sent total alone. The follow-up in `abc9dae` also checks the approval subtotal. It takes the higher of each line's quoted and calculated value, with discount lines contributing zero. [Approval policy](../backend/app/routers/requests.py#L131)

### 2.2 `make submission` and the dev kit

**Problem:** the Makefile reported lint, format, e2e, dependency and container checks as "not applicable".

**Cause:** the starter ships `.dev-kit/manifest.json` with profile `minimal` and `docker: false`. It is project config, not a limit of the environment. The checks that did run were the Makefile's own typecheck, pytest and build, plus the secrets scan and Semgrep.

**Attempted fix:** change the manifest to `fullstack` with Docker on.

**Why it was rejected:** the kit's other profiles call commands that don't exist here. There is no `uv.lock`, no mypy, no frontend lint, format or test scripts, no `tests/e2e`, no `compose.postgres.yaml`, and no Trivy. It would break `make submission` and the pre-push hook. Kept `minimal` and documented it in the PR.

**Also hit:** a first build failed on a missing `next-server.js.nft.json`, because another thread's `next dev` was writing to the same `.next` directory. A clean rebuild passed.

### 2.3 Docker access

**Problem:** `permission denied` on `/var/run/docker.sock`, so no stack and no browser benchmarks.

**Cause:** the socket is `root:docker` (mode 660). The user was later added to the `docker` group, but the already-running session didn't carry the group.

**Solution:** `sg docker -c "docker compose up --build -d --wait"`, which runs a command with the group and needs no sudo. Stack command: `docker compose up --build -d --wait`.

**Also:** Playwright's bundled Chromium wasn't installed, so benchmarks ran with `LIO_BENCHMARK_BROWSER=chrome` (installed Google Chrome).

### 2.4 Branches and the PR

**Problem:** the workspace is shared by several threads, which switched branches under me. Another thread merged and pushed everything into `origin/main`, so a PR into `main` would have been empty.

**Solution (with explicit approval):** created `feat/case-study-submission`, merged the extraction branch, reset `origin/main` to the starter commit with a lease-protected force-push, kept a local backup branch, and opened PR #2 so reviewers get a real diff. The final merge went through the PR (not a direct push), so the diff and description are preserved.

### 2.5 Acme commodity rules

**Discovery:** I had told you the two threads covered all three required features. That was wrong. The commodity rules did not exist anywhere in the repo.

**Findings:**
- The taxonomy had no group named "IT Hardware" or "Office Supplies". The benchmark expects those exact labels.
- The brief leaves "small" subscription undefined.

**Solution:**
- Add the two groups through the idempotent seed (ids 2001 and 2002).
- Deterministic keyword rules applied after the model's answer: cable ties, toner, and "software + subscription" under $2,000 (assumption, flagged for Acme to confirm).
- Conflicting rules keep the model's choice.
- Hide Acme's two groups from other tenants' classification.

**Collision:** another thread built the same feature at the same time in the same checkout (same ids even). I deleted my duplicate module and kept its cleaner design, adding only the tenant filter and the router plumbing.

### 2.6 Quote 4120 flake

**Problem:** the browser benchmark sometimes included the optional $430 vertical logo on quote 4120. It failed 2 of 17 live runs (about 12%), although the earlier direct model comparison showed 8 of 8 clean.

**Fix:** reconcile the extracted lines with the quote's printed "Items subtotal (net)" ($1,337.26). If the lines overshoot, drop the one smallest set of non-charge lines that explains the excess to the cent. Shipping, tax, freight, handling and recycling lines are never dropped. No action when there is no printed subtotal or the explanation is ambiguous. Works regardless of the model.

**Result:** 15 of 15 repeated live runs passed, with a unit test using the real quote text.

### 2.7 Organization settings (ticket 03)

**Problem:** the $2,000 threshold and the commodity rules were keyed to the literal slug `acme`.

**Solution:** both moved into `Organization.settings` (`approval_threshold`, `commodity_rules`). The seed gives Acme today's values. A new organization has no policy, so every request needs approval. Rules are validated (valid regex, known group, non-negative amounts). Written test-first at the API level.

**Trap avoided:** the settings `PATCH` replaced the whole object, so changing required fields would have wiped the rules. It now merges.

### 2.8 Walmart baseline and the prompt regression (the interesting one)

**Goal:** prove other tenants' classification is unchanged. I ran the starter commit as a second stack (ports 3300/7300/5433, same model) and recorded Walmart's results as a baseline.

**Finding:** the final app differed from the starter for Walmart printer toner (Toner Cartridges became Office Equipment), 3 of 3 rounds. Not caused by the Acme rules.

**Ablation (real model, same inputs):**

| Variant | Walmart toner result |
|---|---|
| Starter prompt, t=0.3 or t=0 | Toner Cartridges 5/5 |
| Final prompt (group list at top), t=0 or t=0.3, or starter system message | Office Equipment 5/5 |
| Group list after the document | Toner Cartridges 5/5 |
| Remove the "office decor" hint | Office Equipment 5/5 |
| Neutral JSON example | Office Equipment 5/5 |

**Cause:** where the commodity group list sits in the extraction prompt, not the temperature, system message or rules.

**Attempt 1 (failed):** put the list right after the quote text. This fixed toner but broke quote OF2312380: the model dropped the acrylic logo line every time (6 of 6 rounds failed).

**Attempt 2 (final):** tried three more placements and scored each on toner, OF2312380 and 4120 together:

| Placement | Toner | OF2312380 logo kept | 4120 |
|---|---|---|---|
| Top (original) | Office Equipment 3/3 (wrong) | 3/3 | 3/3 |
| **A: before the field list, after the base-offer rules** | **Toner Cartridges 3/3** | **3/3** | **3/3** |
| B: inside field 7 | mixed | 3/3 | 3/3 |
| C: just before the JSON format | mixed | 1 of 3 dropped | 3/3 |

Placement A was applied. Walmart's three results then matched the starter baseline in 3 of 3 rounds, and extraction plus quote-edits passed 8 of 8 rounds.

### 2.9 Other obstacles

- **OpenAI credits ran out** (HTTP 429), partway through verification. All upload tests then failed with "Upload did not populate a vendor", and 6 backend tests failed. Resumed after a new key.
- **Concurrent threads** rebuilt the shared stack and ran Playwright into the same output folder, causing `ENOENT` and connection-refused noise. Worked around with separate Compose projects and ports and separate output folders. Another thread later added `LIO_BENCHMARK_ARTIFACTS` for exactly this.
- **Container security:** another thread patched the Trivy HIGH and CRITICAL findings (`python-jose` to `PyJWT`, Next.js upgrade, base image changes). The code review I ran on my commits flagged that work: an unpinned Go build image for the db service, a `sharp` override past what `next` declares, and the backend move to Alpine.

---

## 3. Final verification

| Check | Result |
|---|---|
| `make submission` (backend tests, typecheck, build, Compose config, secrets, Semgrep) | Exit 0, 54 backend tests with real models |
| Full Playwright suite with `@bonus` | 26 of 26 |
| PDF-input `@catalog` variant | 2 of 2 |
| Walmart tenant control vs starter baseline | Match, 3 of 3 rounds |
| Extraction and quote-edit tests repeated | 8 of 8 rounds |
| Quote 4120 repeats after the fix | 15 of 15 |
| Trivy on the three images (repo's flags) | Clean (reported in the PR, run by another thread) |

Walmart baseline (starter, `gpt-4.1-mini`): cable ties = 49 Production - Consumables, printer toner = 204 Office & Administration - Toner Cartridges, software subscription = 31 Information Technology - Software.

---

## 4. Known gaps and trade-offs at the time of PR #2

- "Small" subscription = under $2,000 is my assumption. Acme must confirm.
- The approval policy trusts the client-sent total.
- Dev-kit `containers` and `browser` checks stay off (`minimal` profile). Trivy and Playwright were run separately.
- Three `npm audit` findings remain (need a major Next.js upgrade).
- No click-to-apply on catalog suggestions.
- Extraction quality is model-dependent. The subtotal check and keyword rules are guardrails, not a guarantee.
- Acme's two new groups appear in the dropdown only for organizations whose rules use them.

---

## 5. Mistakes I made (worth being candid about)

1. Said all three required features were covered. The commodity rules did not exist.
2. Wrote a spec rationale that NaN could bypass the threshold. It couldn't. Negative totals could.
3. Described dev-kit skips as if I had chosen them, without checking why. The cause was the starter's manifest.
4. Took the 8 of 8 direct model comparison as proof for quote 4120. The live browser flow showed about a 12% failure rate.
5. Fixed the toner regression with a prompt move that I only partly verified, and it broke another quote. The multi-case scoring (toner, OF2312380, 4120 together) is what found the right placement.

---

## 6. Takeaways for a presentation

- **Test through the real flow, not just the model.** A direct comparison missed the 12% browser-flow flake.
- **Compare against the original, per tenant.** The starter baseline caught a regression that the Acme-only tests could never see.
- **Prompt structure is behavior.** Moving one block changed classification and line extraction, so score changes on all the known cases at once.
- **Deterministic guardrails beat prompt tweaks** for hard requirements (booking rules, optional lines).
- **Parallel agents in one worktree collide.** Isolate stacks, ports, output folders and branches, and check `git status` before every commit.

## 7. Left for the user

- Give `melia.respress@lio.ai` access to the repo.
- Upload `artifacts/lio-takehome-submission.zip`. The archive includes the tracked submission files, with `.env.example` for setup.
- Send Lio the five-hour progress update.

---

# Part 8: Catalog suggestions, container security and final verification (the catalog thread)

Written by the thread that built the negotiated-price suggestions, fixed the container scan, and ran the final verification and merges. "I" below means that thread.

## 8.1 Catalog suggestions (negotiated prices)

**Problem.** The requester types a free-text line ("dock for two 4K monitors") but the seeded catalog has exact article descriptions. Exact matching would miss most real input, and the negotiated price (for example the Acme Hudson dock at **$314**) would never show.

**Decisions from a short design session** (the options were written down and chosen, not assumed):
- Typo and synonym matching are in v1.
- The negotiated price is shown beside the line, so it can be compared with the price in the quote (the PDF case quotes **$389**).
- Manual and PDF-imported lines get the same suggestions.
- General semantic matching, showing every possible match as the user types. More specs and detail narrow the list to a more exact article.
- Keep PostgreSQL, and store the vectors so real indexing can be added later without redesign.

**What was built.**
- Backend: `GET /articles?suggest=&vendor=`. Embeddings (`text-embedding-3-small`, 512 dimensions) are stored once per distinct description in `article_embeddings`, so a future index (for example pgvector) only has to read that table. Specs in the query (USB-C, 4K, GB, i5) act as hard filters. Product words are matched by word, typo and cosine similarity. Results are scoped to the requester's organization, rank the request's vendor first, and page through all matches.
- Frontend: `CatalogSuggestions.tsx` under each order line, with article number, supplier and negotiated unit price.
- Playwright: `benchmarks/catalog-suggestions.spec.mjs` (8 tests: narrowing, typo, synonym, paging, vendor-first, imported $389 beside $314, Walmart sees nothing).

**Problems on the way and fixes.**

| Problem | Cause | Fix |
|---|---|---|
| A "dock" search returned monitors | The whole sentence, including the specs, was embedded, so "4K" pulled monitors in | Embed only the product words; enforce specs as filters. Cutoff 0.44 with a 0.10 margin |
| My first tests used fake embeddings and mocks | I took the quick route | You said no fake mocks. Replaced with tests that call the real embedding model; they skip only when `OPENAI_API_KEY` is unset |
| A mock-based test from another thread ended up in my commit | Shared working tree | Replaced with a real-model test that other tenants never get Acme's groups |
| `test_extraction_without_api_key` broke | Config started reading `../.env` | The test now clears the key explicitly |

## 8.2 The three failing commodity cases

The benchmark's three Acme cases (cable ties, printer toner, small software subscription) failed because the model alone classified them as generic groups. Two of the groups did not exist in the taxonomy. The fix is in 2.5 above: seed the groups, then apply deterministic rules after the model. PR #3 later added a second tier: if no rule matches, a line is booked to the group of its most similar known booking (cosine 0.55 or higher), and the model's pick is the last resort. The order is rules, then embeddings, then the model.

## 8.3 Container scan (Trivy)

**Problem.** The repo's own `containers` rule (`trivy image --scanners vuln --severity HIGH,CRITICAL --exit-code 1`) failed all three images. CI never ran it because the dev-kit has Docker turned off, so it had gone unnoticed.

**Attempts and final fixes.**

| Image | Finding | What did not work | Final fix |
|---|---|---|---|
| Backend | A critical in `python-jose` with no upstream fix; many OS packages on Debian with no fix available | Waiting for a patch; bumping the Debian image | Replaced `python-jose` with `PyJWT` (same HS256 tokens, so existing sessions still work). Moved to `python:3.12-alpine` and removed pip from the runtime layer |
| Frontend | Next.js 15.5.3, nested `postcss` and `sharp`, npm's bundled tools in the runtime image | `npm audit fix` alone left nested copies | Next.js 15.5.31, npm `overrides` for `postcss` and `sharp`, runtime stage drops npm and runs `apk upgrade` |
| Database | `gosu` in the stock Postgres image was built with a vulnerable Go | The stock image cannot be patched in place | `docker/db.Dockerfile`: `postgres:16-alpine` plus `apk upgrade` plus `gosu` 1.20 built with a current Go. Still Postgres 16, so existing data volumes open |

**Result.** All three images exit 0, scanned again on the final build.

**Why three images.** They are the three Compose services: backend, frontend and database. The database one is a thin build that exists only for the security fixes. Unused leftovers (old `python:3.12-slim`, stale starter images, about 6 GB of build cache) were removed; other threads' running images were left alone.

**Side fix.** PyJWT warned about the 23-byte dev secret. The dev defaults are now 32 bytes or longer.

## 8.4 Why the benchmark kept not being "fully verified"

This was the part that looked like many unrelated Docker problems. They had three causes.

1. **Shared stack.** Several threads used the same Compose project and ports (3200, 7200, 5432) and rebuilt it while others were mid-run. Pages bounced to sign-in, or `localhost` refused connections. Two of the three failures in my last full run were exactly this: the containers were recreated during the `@bonus` tests, and the backend log showed no errors.
2. **Shared report folder.** Overlapping Playwright runs wrote to the same `artifacts/benchmark/` and failed with `ENOENT`. Fix: `LIO_BENCHMARK_ARTIFACTS` (documented in `benchmarks/README.md`).
3. **Credits.** The OpenAI key ran out (HTTP 429), so every upload test failed with "Upload did not populate a vendor". Re-run after the top-up.

Smaller stumbles: a shell variable that did not persist between commands pointed one run at a stale port, and another thread's `next build` clobbered the shared `frontend/.next`.

**Final approach.** Build from a clean checkout of the exact commit, in its own Compose project (`lio-bench`) on ports 3300 and 7300 with no published database port, with its own report folder. Nothing else can rebuild it. The recipe is saved in my notes for the next run.

## 8.5 The regression the isolated run exposed

The first clean full run gave 23 of 26. Two failures were the container collision above. The third was real: quote **OF2312380** dropped its acrylic logo line, every time.

**Bisect (real model, Acme settings, one commit at a time):**

| Commit | Logo line |
|---|---|
| `12808b3` | kept |
| `43dd46e` (settings per organization) | kept |
| `fa43d16` (group list moved to just after the quote text) | **dropped** |

**Cause.** `fa43d16` fixed Walmart's toner classification by moving the commodity group list next to the quote text, and that made the model skip the logo line. This is the same trap as 2.8: prompt layout changes behavior, so it has to be scored against every known case at once.

**Fix.** The list sits after the base-offer rules, before the field list (the "placement A" from 2.8). Another thread already had this edit uncommitted in the shared tree; I confirmed it with three real extractions (all three lines each time), then committed it as `62db17a`.

## 8.6 Final verification and merges

| Check | Result |
|---|---|
| `make submission` at `62db17a`, real key | Exit 0; 54 backend tests; secrets scan and Semgrep clean |
| Full Playwright suite with `@bonus`, isolated stack | **26 of 26** |
| PDF-input `@catalog` variant | 2 of 2 |
| Walmart controls against the starter baseline | All three match |
| Trivy on the freshly built images | Backend, frontend and database all exit 0 |
| PR #3 tip (`48caa24`), tested separately | 77 backend tests; 26 of 26 |
| CI on both PRs | `project`, `engineering`, `security` passed; `containers` and `browser` skipped by the manifest |

- **PR #2** merged at 23:33 UTC at `62db17a`, the commit I verified. It was not merged by me; another thread or the account owner did it.
- **PR #3** merged a few seconds before my own merge call, which GitHub then refused. Its final tree is identical to the one I tested.
- At that point `main` was `2ed2fa3`. I updated PR #2's description to match these results.

## 8.7 Mistakes in this part

1. Wrote fake-embedding tests first, against the intent of the task. Replaced with real-model tests.
2. Let a mock-based test from another thread into my commit because I staged a shared file without reading the diff.
3. Described interrupted benchmark runs as passing in the first PR description. Fixed by re-running cleanly instead of explaining the gaps away.
4. Blamed all three failures on the collision until the logs showed the backend was healthy. Only two of them were. Checking the error text and the commit history, not only the failure count, found the third.

## 8.8 Open issues at the time

- CI `containers` and `browser` jobs stay skipped until `.dev-kit/manifest.json` leaves the `minimal` profile. Enabling them needs a frontend lint and format setup and a `tests/e2e` package.
- Three `npm audit` findings remain; they need a major Next.js upgrade. The HIGH and CRITICAL container scan is clean.
- PR #3's images were not re-scanned (no Dockerfile or dependency changes since the scanned commit).
- Real-model tests need credit on the OpenAI key; without a key they skip rather than fail.
- The app on 3200 and 7200 may not run the merged code; another thread built it.

The audit follow-up enabled CI image scanning and npm audits for both packages. See the updated [verification commands](development.md#tests).
