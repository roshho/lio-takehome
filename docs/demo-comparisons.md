# Lio demo comparisons

## What to show live

1. **Quote extraction.** As the Acme requester, upload `QT-4120-Cust-14918.pdf`. Show the warning about alternatives, the **$622** horizontal logo, and the **$1,686.14** grand total. Point out the optional **$430** vertical logo in the source PDF and show that it stays out of the order lines. [Source quote](../data/quotes/QT-4120-Cust-14918.pdf)
2. **Catalog pricing and search.** Upload `catalog-dock.pdf`. Show the **$389 quoted unit price** beside the **$314 negotiated price**. Open a fresh request and type the notebook description from the comparison below. Show that it finds a laptop with the requested specs. [Practice inputs ZIP](../artifacts/manual-testing-inputs.zip)
3. **Editable booking rules.** As the Acme admin, open **Organization → Settings → Booking Rules**. Change the toner rule from **IT Hardware** to **Office Supplies** and save. Upload `printer-toner.pdf` on a fresh Acme request and show **Office Supplies** preselected. Restore the toner rule to **IT Hardware** and save again. [Walkthrough](manual-testing-walkthrough.md#show-that-an-admin-can-change-a-booking-rule)
4. **Buyer approval.** Show a **$1,999.99** request with **Approval not required** and a **$2,000.00** request in the buyer queue. If time allows, show how changing an approved request sends it back for a decision. [Approval steps](manual-testing-walkthrough.md#5-test-the-approval-boundary-and-try-to-bypass-it) · [Approval edit clip](../artifacts/review-recording/3-approval-after-edit.mp4)

Start with the OpenAI key configured for extraction and semantic search. The demo accounts are `requester@acme.com`, `admin@acme.com`, `buyer@acme.com`, and `admin@walmart.com`, all with password `demo1234`. The [manual walkthrough](manual-testing-walkthrough.md#set-up-once) has startup steps and the expected fields for all five quotes.

## Catalog matching with and without embeddings

The starter required a separate catalog lookup. These results compare two search modes in the current app using the same Acme catalog.

| Input | Word matching and exact codes | With embeddings available |
| --- | --- | --- |
| `14-inch business notebook i5 16 GB 512 GB solid-state drive` | **No catalog matches** | Matching laptops included Hudson Systems `HUD-00004` at **$1,534.00**. The catalog calls it a **laptop** with an **SSD**. |
| `HUD-00001` | Hudson Systems USB-C dual 4K docking station at **$314.00** | Same article and price. An exact code uses a direct lookup. |

The catalog price comes from the seeded article. When the dock PDF was imported, the form kept **$389.00** as the quoted unit price and displayed **$314.00** as the negotiated suggestion. The same Acme article was absent from Walmart's suggestions. Both checks passed in the PDF-input browser run. [Embedding comparison notes](../artifacts/embedding-comparison.md) · [Catalog search test](../benchmarks/catalog-suggestions.spec.mjs#L50) · [PDF-input browser report](../artifacts/benchmark-8a694d4-pdf-catalog/report/index.html)

## Booking rules, similar purchases, and tenant isolation

Acme checks its explicit booking rules first. A line can also match a known booking by meaning when no rule applies. In one live check, **Tie wraps 200mm nylon**, one pack at **$40**, started as **Consumables** after extraction. Matching against Acme's cable-tie example changed it to **Electrical Engineering**. Both results use the same extraction response. [Recorded comparison](../artifacts/embedding-comparison.md) · [Booking example test](../backend/tests/test_booking_examples.py#L147)

| Quote | Acme with its seeded rules | Walmart starter result | Walmart after the changes |
| --- | --- | --- | --- |
| Nylon cable ties, 8 inch, 100-pack · $18 | Electrical Engineering | Production → Consumables | Production → Consumables |
| Black laser printer toner cartridge · $86 | IT Hardware | Office & Administration → Toner Cartridges | Office & Administration → Toner Cartridges |
| Small software subscription, 2 seats, monthly · $24 | Office Supplies | Information Technology → Software | Information Technology → Software |

All three Acme groups persisted after saving and refreshing. All three Walmart results matched the recorded starter. The software case is a $24 plan. The current rule applies below a provisional **$2,000** cutoff, pending Acme's definition of *small*. [Walmart starter baseline](../artifacts/walmart-starter-baseline.json) · [Browser report with tenant controls](../artifacts/manual-walkthrough-benchmark/report/index.html)

The admin settings test covered adding a rule, rejecting a malformed pattern, saving and editing a rule, applying the edit to a fresh toner quote, and removing the rule. It used a separate test organization to preserve Acme's demo settings. [Booking rules report](../artifacts/booking-rules-verified/report/index.html)

## PDF parsing and extraction

### Which parser kept the priced rows together?

All four methods found **43/43** sampled evidence values across the five PDFs. For a row to count as aligned, its description or article code and both printed prices had to appear together in order on one extracted line. [Transcription benchmark](../artifacts/transcription-benchmark.json)

| Parser | Aligned priced rows |
| --- | ---: |
| pypdf plain, the starter method | 2/10 |
| pypdf layout, the current method | 10/10 |
| Poppler layout | 10/10 |
| Tesseract OCR | 6/10 |

### Which model extracted the base offer correctly?

This earlier comparison held the prompt, pypdf layout input, and temperature 0 fixed. A clean run matched the vendor and any printed tax ID, excluded alternative rows, and matched the base offer's line totals. [Per-quote model results](../benchmarks/extraction-model-comparison.md#3-a-stronger-model-fixes-both)

| Model | Clean runs across five quotes | What stood out |
| --- | ---: | --- |
| `gpt-4o-mini` | 24/40 | Included the optional vertical logo on 4120 and identified the buyer as the vendor on the Apple quote. |
| `gpt-4o` | 15/15 | Clean in the three runs per quote. |
| `gpt-4.1` | 12/15 | Missed all three OF2312380 runs under this scoring. |
| `gpt-4.1-mini`, the current default | 40/40 | Clean in the eight runs per quote in this comparison. |

The later direct scorer passed **4/5** and missed the **$350 acrylic logo** on OF2312380. The Acme browser recheck kept that line in **3/3** uploads. The direct scorer ran without Acme settings and used an in-memory database. For the demo, show the **$350 line** as well as the **$1,413.10 total**. A correct total alone cannot confirm that all purchased lines were extracted. [Direct extraction log](../artifacts/extraction-current-8a694d4.log) · [Acme browser recheck](../artifacts/benchmark-8a694d4-of2312380/report/index.html) · [Original benchmark and prompt experiment](case-study-summary.md#28-walmart-baseline-and-the-prompt-regression-the-interesting-one)

## Approval boundary and regression checks

| Manual order total | Approval badge | In buyer's pending queue? |
| --- | --- | --- |
| $1,999.99 | Approval not required | No |
| $2,000.00 | Pending | Yes |
| $2,000.01 | Pending | Yes |

These checks used a single order line and no quote adjustments. The approval policy compares the final quote total and the approval subtotal and uses the larger amount. Changing procurement details after a buyer decision sends the request back to **Pending**. The browser suite also verified that double-clicking **Create Request** saved one request and preserved a fractional quantity of **0.5**. [Browser report](../artifacts/manual-walkthrough-benchmark/report/index.html) · [API policy](agents/api.md#reuse-the-existing-implementation)

The full walkthrough run passed **27/27** browser checks. A later, focused run after the rules editor was added passed **4/4** checks, including the editor and the three Acme bookings. These are saved runs from the five supplied PDFs and synthetic demo inputs. The linked raw reports and recordings are local workspace artifacts.
