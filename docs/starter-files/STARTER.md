# Lio case study implementation starter

Work in the Acme Corp tenant. Use the [case brief](FDE-Case-Study.md) for the original requirements and the [development guide](../development.md) for startup and demo accounts.

## Establish the baseline

- [ ] Start the app and sign in as `requester@acme.com`.
- [ ] Upload the [five sample quotes](../../data/quotes/) and record any upload errors or incorrect or missing fields against the source PDFs.
- [ ] Try creating a request with an item from the Acme catalog and note what the form currently suggests.

## Customer requirements

Run the [browser benchmark](../../benchmarks/README.md) against the finished app to check these requirements.

- [ ] **Reliable PDF extraction.** Compare the results for all five sample quotes before and after the change. Capture remaining failures or uncertain fields.
- [ ] **Negotiated catalog prices.** Suggest matching articles from the requester's organization when creating a request. Check that the suggestions show the negotiated prices and that articles from other tenants stay isolated.
- [ ] **Acme commodity groups.** Verify that cable ties map to Electrical Engineering, printer toner to IT Hardware, and small software subscriptions to Office Supplies. Check that the change preserves other tenants' categorisation.
- [ ] **Optional approval threshold.** Check that requests below $2,000 can bypass buyer approval and that a $2,000 request still follows the approval flow.

## Five-hour handoff

- [ ] Prioritize work within the five-hour timebox and share progress with Lio at the end of it.
- [ ] Capture the checks run, results, trade-offs, and remaining work in the PR description. Follow the [submission instructions](../../instructions.md#submission) for access and the ZIP.
