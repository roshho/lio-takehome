# Lio manual testing walkthrough

Use this guide to rehearse the Acme demo and check what happens when an input is wrong. Allow about 25 minutes for a full pass. For a short recording, show the 4120 upload, the $389 quote beside the $314 catalog price, the saved toner classification, and the buyer approval boundary.

- [One-minute feature demo](../artifacts/review-recording/1-requirements.webm) shows extraction, toner booking, catalog suggestions, and the buyer queue.
- [13-second approval edit demo](../artifacts/review-recording/3-approval-after-edit.mp4) shows an approved request returning to **Pending** after its total changes.
- [Practice inputs ZIP](../artifacts/manual-testing-inputs.zip) contains four synthetic vendor quotes and one intentionally invalid file. These files and the clips are local artifacts. The five original quotes are in [`data/quotes`](../data/quotes/).

## Set up once

1. Start the local demo using the [README quick start](../README.md#start-the-demo). Configure the supplied OpenAI key in the root `.env` for quote extraction, automated commodity booking, and semantic catalog matching. Manual requests, exact article lookup, and approvals also work with the key left blank.
2. Open [the app](http://localhost:3200) and sign in as `requester@acme.com`. Use separate browser profiles for `buyer@acme.com` and `admin@walmart.com` so switching roles keeps each session intact. All three seeded accounts use `demo1234`.
3. Unzip the practice inputs and keep them and the original quotes handy. Record the browser window after signing in. Keep `.env`, account setup, and terminal output with credentials outside the recording. Use unique request titles by adding the time or your initials to each `RW` title below.
4. For every request you save, enter `Demo Requester` in **Requestor Name**. Click **Create Request**, then **View** on your exact title in **Requests**. Refresh the detail page to verify saved values. Start each upload on a fresh **New Request** form unless the step asks you to retry in place.

## 1. Extract and reconcile the five vendor quotes

1. As the Acme requester, open **New Request → Upload Vendor Offer → Click to upload**. Upload 4120 first. Wait for **PDF extracted successfully! Review and submit.**
2. Compare the seller, **Tax ID**, order lines, and **Total Cost** with the table and the source PDF. The generated title should describe the purchase. Equivalent seller names and units are fine. Fees may appear as separate lines or contribute to **Quote adjustment ($)**. Check actual purchased lines as well as the total.

| File to upload | Seller and tax ID | What must appear in the imported request |
| --- | --- | --- |
| [QT-4120-Cust-14918.pdf](../data/quotes/QT-4120-Cust-14918.pdf) | Greenmantle Moss Studio · `85-3252405` | **$1,686.14**. One discounted moss panel at **$715.26** extended and one included horizontal logo at **$622.00**. The **$430.00** vertical logo stays outside the order lines. Show the alternatives warning. |
| [QT-OF2312380-Cust-57692.pdf](../data/quotes/QT-OF2312380-Cust-57692.pdf) | verdeform or Bloomcraft Interiors · tax ID absent | **$1,413.10**. Forest ball moss **13.78 sq ft × $52.00 = $716.56**, edge greening **15.75 linear ft × $7.65 = $120.49**, and one **$350.00** acrylic logo. The optional moss duo surcharge stays outside the order lines. |
| [QuoteA0492_23.Pdf](../data/quotes/QuoteA0492_23.Pdf) | Hollis Greenscapes · `94-1985704` | **$2,042.15**. Base moss panel **$1,560.00** and transport and packing **$320.00**. Items **1.1a** and **1.1b** are alternatives and stay outside the order lines. |
| [Quote_1__Lio_Technologies_Inc__1x_MBA___2214703918.pdf](../data/quotes/Quote_1__Lio_Technologies_Inc__1x_MBA___2214703918.pdf) | Apple or Apple Business Team · `94-2404110` | **$1,534.59**. One MacBook Air **$1,409.06**. The gross total includes **$121.53** tax and the **$4.00** recycling fee. |
| [Quote_Hartwell_Cleveland_ACME_Grinding_Machine.pdf](../data/quotes/Quote_Hartwell_Cleveland_ACME_Grinding_Machine.pdf) | Hartwell Industrial Tools · tax ID absent | **$18,402.50**. One grinding machine **$15,000.00**, one delivery, installation, and commissioning service **$2,000.00**, and **$1,402.50** tax included in the gross total. |

3. On 4120, change only the **Description** of the $622 logo to `Horizontal logo, corrected wording`. **Total Cost** should stay at **$1,686.14**. Change its **Amount** from `1` to `2`. Total Cost should become **$2,308.14** and Quote adjustment should keep its original value. Restore Amount to `1` and confirm **$1,686.14** again.
4. Save 4120 as `RW 4120`, keeping the extracted commodity group. If the group is blank, note it before selecting a group for this save check. Reopen and refresh the request. **Details** should show **$1,686.14**, the order lines should match the reviewed form, and **Original Document** should display the uploaded PDF. For the remaining quotes, review the forms against the table. Saving each one is optional.

**Capture.** Show the price and alternatives in the source PDF, then the app warning, included lines, and total. Finish on the persisted detail page. For OF2312380, show the $350 logo row explicitly. A correct grand total can coexist with an omitted line. If it is missing, record the mismatch before retrying once on a fresh form and keep both observations. [Source expectations](../benchmarks/quotes.mjs) · [Extraction observations](case-study-summary.md#latest-benchmark-results)

## 2. Reject an invalid upload and recover

1. Open a fresh **New Request** form and upload `not-a-quote.pdf` from the practice ZIP. It contains plain text saved with a `.pdf` extension. You can recreate it in a plain-text editor using the sentence `This fixture contains plain text only.`
2. Expect the red **Failed to parse PDF** message, an empty vendor and order lines, and an upload control you can use again. The filename can remain visible after the error. The error banner is the result to check.
3. On the same form, upload the valid 4120 PDF. Expect the parse error to clear, the extraction success banner to appear, and the total to become **$1,686.14**. Leave this draft unsaved.

**Capture.** Keep the error and the successful retry in the same clip. This proves the rejected upload leaves the requester able to recover.

## 3. Show negotiated pricing and tenant isolation

1. As the Acme requester, upload `catalog-dock.pdf`. Scroll to its order line. Expect **Unit Price ($)** and **Total Cost** to stay at **$389.00**. The suggestion below the line should show **HUD-00001**, **Hudson Systems Inc.**, and **$314.00 / piece**. The two prices should be visible together.
2. In a fresh form, set **Vendor Name** to `Hudson Systems Inc.` and use **Add Line**. In the line's **Description**, enter `dock`, then `dock USB-C dual 4K`. Wait for the panel after each change. With semantic matching configured, expect a narrower list that still contains the dual 4K model and excludes the Thunderbolt 4 and USB-C 90 W variants. Replace the description with `banana`. Expect **No catalog matches.**
3. As Walmart admin, start a fresh **New Request**, set that same vendor, and enter `hud-00001` in a new line. Wait for the search to settle. Expect **No catalog matches.** and no Acme price. As a positive control, switch back to Acme and enter the same article number. Acme should still see **HUD-00001** at **$314.00 / piece**. Leave these drafts unsaved.

**Capture.** Hold on both prices in the imported line, then show the same article number in the two sessions with the signed-in account visible. For a short run with the key blank, type the article number and manually enter `389` as Unit Price to show the two prices.

## 4. Prove Acme's commodity bookings persist

1. As the Acme requester, upload each practice quote on a fresh form. Inspect **Commodity Group** before touching it. The dropdown displays a numeric code and category before the group name.

| Practice PDF | Purchase on the quote | Quoted total | Group the app should select and save |
| --- | --- | --- | --- |
| `cable-ties.pdf` | Nylon cable ties, 8 inch, 100-pack · 1 pack | $18.00 | **Electrical Engineering** |
| `printer-toner.pdf` | Black laser printer toner cartridge · 1 piece | $86.00 | **IT Hardware** |
| `software-subscription.pdf` | Small software subscription, 2 seats, monthly · 1 subscription | $24.00 | **Office Supplies** |

2. Save each request as `RW Cable ties`, `RW Toner`, or `RW Software`. Open **View** and refresh. **Details → Commodity Group** should still display the expected group. If an import picks the wrong group, record the selection before making a correction. An edited selection exercises manual booking only.
3. For a control, upload the same toner PDF as Walmart admin. Compare the observed group with the Walmart starter baseline, **Office & Administration → Toner Cartridges**. The full three-case starter comparison is documented in the [benchmark guide](../benchmarks/README.md#compare-another-tenant-with-the-starter).

**Capture.** Show the preselected Acme group and the same group on the saved request after refresh. A short demo can use toner and show the other two results in the benchmark report. The case brief leaves “small” open. The tested example is the $24 two-seat monthly plan, and the current Acme implementation uses a $2,000 cutoff. [Case study notes](case-study-summary.md#current-implementation)

### Show that an admin can change a booking rule

1. Sign in as `admin@acme.com` and open **Organization → Settings → Booking Rules**. Find the toner rule. It should map to **IT Hardware** in the seeded demo.
2. Change its **Commodity group** to **Office Supplies** and click **Save booking rules**. Refresh and reopen **Settings** to show the saved change.
3. As the Acme requester, upload `printer-toner.pdf` in a fresh **New Request**. Expect **Office Supplies** to be preselected. Leave the draft unsaved, then restore the toner rule to **IT Hardware** and save again.

If you only have the Git checkout, create copies with a text editor and print each to PDF. Use `Benchmark Supply Company` as the seller for the three booking quotes. Use `Hudson Systems Inc.` and `HUD-00001 Docking station USB-C, dual 4K` for the dock. Include `Vendor quotation`, the item description, quantity `1`, the unit from the table or `piece` for the dock, the USD unit and extended prices, and `Grand total (USD)` with the same amount.

## 5. Test the approval boundary and try to bypass it

1. As the requester, create three manual requests titled `RW 1999.99`, `RW 2000.00`, and `RW 2000.01`. For each use vendor `Benchmark Supply Company`, commodity group **Office Equipment**, and one `Office worktable` line with **Amount** `1` and **Unit** `piece`. Set **Unit Price ($)** as shown below. Leave the vendor PDF blank so Total Cost equals the one line.

| Unit price and total | Request detail badge | Buyer queue |
| --- | --- | --- |
| $1,999.99 | **Approval not required** | Absent from **Pending** |
| $2,000.00 | **Pending** | Present with **Approve** and **Reject** |
| $2,000.01 | **Pending** | Present with **Approve** and **Reject** |

2. Open `RW 2000.00` as the requester. The **Pending** badge should be visible and approval controls should be absent. Switch to the buyer, open **Approvals**, and inspect the three results before deciding. Approve `RW 2000.00`. It should leave **Pending** and show **Approved** in **Recent approval outcomes** and on its detail page.
3. As the requester, open `RW 2000.01`, choose **Edit**, set **Total Cost ($)** to `1999.99`, then click **Save Changes**. The detail total should display **$1,999.99** and the order line should still be **$2,000.01**. It should stay **Pending** and remain in the buyer queue after refresh. The approval rule uses the larger of the quote total and the approval subtotal.
4. As the requester, open the approved `RW 2000.00`, click **Edit**, set **Department** to `Facilities`, and save. The badge should return to **Pending**. **Activity** should show **Request changed and needs a new buyer decision**. Refresh the buyer queue and check that it again offers **Approve**.

**Capture.** Show the one-cent boundary in the detail badges and the buyer queue. For the edit test, capture the original **Approved** badge, saved change, return to **Pending**, and activity entry.

## 6. Double-submit a fractional order

1. As the requester, start a manual request titled `RW Fractional`. Fill the requestor and vendor, select **Office Equipment**, and add one `Cable by the meter` line. Set **Amount** to `0.5`, **Unit** to `meter`, and **Unit Price ($)** to `20`. Expect **Total Cost** of **$10.00**.
2. Double-click **Create Request**. When **Requests** opens, expect exactly one row with your unique title. Click **View**, refresh, and check for **0.5 meter × $20.00** and **$10.00** on the detail page.

**Capture.** Start at the decimal amount and end on the single saved row and fractional quantity. This checks both duplicate prevention and saved precision.

## Record the result and prepare the handoff

- For any mismatch, capture the input filename or typed values, account, expected result, actual result, and whether it happened again. Keep the draft screenshot or saved request URL. Record a blocked extraction separately from a field mismatch.
- Use one clip for the case requirements and a second clip for failures and recovery. Pause briefly on each number or status. Trim extraction waits and account switching. Keep a copy of the unedited evidence if results are inconsistent.
- To reproduce the checks with the app running, follow the [Playwright setup](../benchmarks/README.md#run-the-final-checks), then run `LIO_BENCHMARK_BONUS=1 npm --prefix benchmarks test`. Open the report with `npm --prefix benchmarks run report`. To check the starter commodity baseline automatically, use `LIO_BENCHMARK_COMMODITY_BASELINE` as described in the benchmark guide.
- For the Lio handoff, share the PR against `main` and upload the solution ZIP. Give the named reviewer repository access as described in the [submission instructions](../instructions.md#submission). The PR description should cover the implementation, checks run, trade-offs, and unresolved issues. Run `make submission` before pushing. Exclude `.env` and the API key from the ZIP and recordings. The sample uploads are demo inputs. The recording is optional supporting evidence.
