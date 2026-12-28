# Lio case benchmark

Run these browser workflows against the seeded app from the [development guide](../docs/development.md). Use a local demo database. Successful commodity and approval cases create requests prefixed with `[Case benchmark …]` so you can find them afterward. At or above the optional approval threshold, the buyer also approves the benchmark request.

## Run the final checks

From the repository root, with the app running:

```sh
npm --prefix benchmarks ci
npm exec --prefix benchmarks -- playwright install chromium
npm --prefix benchmarks test
```

The browser uses `http://localhost:3200` by default. Set `LIO_BENCHMARK_URL` for a different app URL or `LIO_BENCHMARK_BROWSER=chrome` to use installed Google Chrome. Upload workflows use the app's configured extraction provider. The smoke test, manual catalog run, and approval tests work without an extraction key.

```sh
npm --prefix benchmarks test -- --grep @smoke
npm --prefix benchmarks test -- --grep @extraction
npm --prefix benchmarks test -- --grep @quote-edits
npm --prefix benchmarks test -- --grep @catalog
npm --prefix benchmarks test -- --grep @suggestions
LIO_BENCHMARK_CATALOG_INPUT=pdf npm --prefix benchmarks test -- --grep @catalog
npm --prefix benchmarks test -- --grep @commodity
npm --prefix benchmarks test -- --grep @settings
LIO_BENCHMARK_BONUS=1 npm --prefix benchmarks test -- --grep @bonus
```

Each run replaces the reports under `artifacts/benchmark/`. Set `LIO_BENCHMARK_ARTIFACTS` to a different absolute folder when two runs may overlap; sharing one folder makes both fail with `ENOENT` errors. Save that directory elsewhere before another invocation if you want to compare runs. The HTML report includes failed steps, screenshots, traces, and JSON attachments containing browser observations. Open it with `npm --prefix benchmarks run report` or read the machine-readable `artifacts/benchmark/results.json`.

## What to look for

| Workflow | Acceptance criteria |
| --- | --- |
| Vendor quotes | All five PDFs populate the form. The seller, source-backed tax ID, grand total, and actual priced lines match [the transcribed expectations](quotes.mjs). The report records the shown fields and flags disagreements individually. |
| Quote edits | The form flags optional items for review. Description edits preserve the quoted total. Quantity changes and line removal update the subtotal while retaining the editable quote adjustment, and the corrected total is saved. |
| Negotiated catalog prices | The Acme requester sees the seeded Hudson article `HUD-00001` for a USB-C dual 4K dock and its **$314** negotiated unit price. Walmart cannot see that Acme suggestion using the same input. The optional PDF path quotes **$389** so the quoted and negotiated prices can be distinguished. Use the path supported by the finished UI. |
| Catalog suggestions | The panel under each order line narrows as specs are added, tolerates a typo and a synonym, pages through every match, ranks the request vendor first, keeps an imported $389 quote price beside the $314 negotiated price, and stays empty for Walmart. These tests use the app's real embeddings, so the backend needs `OPENAI_API_KEY`. |
| Commodity rules | Upload three synthetic single-line quotes. Acme must select and save **Electrical Engineering** for nylon cable ties, **IT Hardware** for black printer toner, and **Office Supplies** for a small two-seat monthly software subscription. |
| Booking rule settings | An admin creates a rule, sees an error for an invalid pattern, edits the saved group, and verifies that a new quote uses it. The test uses a separate benchmark organization and removes its rule afterward. |
| Optional approvals | A **$1,999.99** request skips the buyer queue and requires no buyer action. **$2,000.00** and **$2,000.01** enter the buyer queue and can be approved through the UI. |

The quote expectations compare displayed amounts at cent precision. They accept known vendor name variants and equivalent units. Explicit freight, tax, and recycling charges may appear separately. The quotes establish the correct gross total, including a discount on quote 4120 and the Apple recycling fee. Quote numbers and source pages are in the fixture. Generated titles are checked for product meaning. Department and commodity group can be reviewed separately when the source lacks an unambiguous value.

## Compare PDF transcription separately

Use the vendor PDFs as the reference for document fields and the [Acme brief](../docs/starter-files/FDE-Case-Study.md#3-the-categorisation-doesnt-match-how-we-book-things) as the reference for the three booking rules. The synthetic subscription case explicitly says it is small. The brief leaves the general size cutoff open. Treat prior bookings and model output as observations until Acme confirms their labels.

```sh
node benchmarks/transcription.mjs
node benchmarks/transcription.mjs pypdf poppler
node benchmarks/transcription.mjs --text-dir /path/to/transcripts saved
```

The full run compares plain `pypdf` (`pypdf`), the app's parser from `backend/.venv` (`pypdf-layout`), Poppler's `pdftotext -layout`, and Tesseract English OCR on pages rendered by `pdftoppm` at 200 DPI. `LIO_BENCHMARK_PYTHON` can point to another Python environment with the backend dependencies. To check text from another OCR or vision model, use UTF-8 files named after each source PDF with a `.txt` extension.

The runner writes per-quote evidence checks, row checks, and elapsed milliseconds to `artifacts/transcription-benchmark.json`. It searches for the vendor, known tax ID, grand-total amount, and recognizable descriptions and amounts from the priced lines. The row check requires a recognizable description or item code and both printed prices, in order, on the same text line. It counts two price occurrences when the unit and extended prices are equal. Wrapped descriptions can still be interpretable to a model. Use the browser extraction checks to verify that the model assigns values to fields, preserves line-item associations, and excludes alternative offers. When comparing models, keep the parser and fixture set fixed and save each browser report with its model and configuration. When comparing parsers, keep the extraction model and prompt fixed.

All four modes found all 43 sampled pieces of evidence across the five quotes. The starter's plain `pypdf` mode kept 2 of 10 priced rows together. `pypdf-layout` and Poppler kept 10 of 10 together, and Tesseract kept 6 of 10. On the Hartwell quote, plain mode puts the grinding machine's prices below its wrapped description. Layout mode puts the machine, quantity, and both prices on one line.

## Compare another tenant with the starter

Run `npm --prefix benchmarks test -- --grep @tenant-control` against the starter using the same extraction configuration as the final run. Record each `observed` value from the Walmart attachments in a local JSON object keyed by `cable-ties`, `printer-toner`, and `software-subscription`. Preserve the exact visible option labels, or the empty string when the app selected no group. Set `LIO_BENCHMARK_COMMODITY_BASELINE` to the absolute path to that JSON file when running the final app. With no baseline file, the controls record observations for review.

## Review a changed interface

If the completed app moves a control, follow the same scenario in the browser and adjust the shared locators in [browser.mjs](browser.mjs) or the test's interaction. Keep the source expectations fixed. If the UI offers an action to apply a catalog suggestion, try it with a quantity of two and verify the resulting line shows the negotiated $314 unit price and $628 extended price. The graded catalog assertion covers the original brief's requirement to surface the suggestion and price.
