# Lio case study implementation starter

Work in the Acme Corp tenant. Use the [case brief](FDE-Case-Study.md) for the original requirements and the [development guide](../development.md) for startup and demo accounts.

## Establish the baseline

- [ ] Start the app and sign in as `requester@acme.com`.
- [ ] Upload the [five sample quotes](../../data/quotes/) and record any upload errors or incorrect or missing fields against the source PDFs.
- [ ] Try creating a request with an item from the Acme catalog and note what the form currently suggests.

## Customer requirements

Run the [browser benchmark](../../benchmarks/README.md) against one branch containing the extraction, commodity group, catalog, and approval changes.

- [ ] **Reliable PDF extraction.** Compare the results for all five sample quotes before and after the change. Capture remaining failures or uncertain fields.
- [ ] **Negotiated catalog prices.** Suggest matching articles from the requester's organization when creating a request. Check that the suggestions show the negotiated prices and that articles from other tenants stay isolated.
- [ ] **Acme commodity groups.** Verify that cable ties map to Electrical Engineering, printer toner to IT Hardware, and small software subscriptions to Office Supplies. Check that the change preserves other tenants' categorisation.
- [ ] **Approval threshold bonus.** Run the `@bonus` benchmark. Confirm $1,999.99 skips buyer approval and that $2,000.00 and $2,000.01 enter the buyer queue and can be approved.

## Five-hour handoff

- [ ] Run `make submission` before pushing the tested branch. Open the PR against `main` and record the checks run, results, trade-offs, and remaining work.
- [ ] Share progress with Lio at the five-hour mark. If an extraction case is still failing, record the affected quote, incorrect field or line, and impact in the PR description.
- [ ] Follow the [submission instructions](../../instructions.md#submission) for reviewer access and the ZIP. Exclude `.env` from the archive.
