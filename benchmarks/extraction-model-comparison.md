# Extraction model and transcription comparison

Why the app extracts quotes with `gpt-4.1-mini` at temperature 0. Run with
`backend/scripts/compare_extraction.py` against the five sample quotes in `data/quotes`.
Prompt: commit `5c9c4ae`. Text: `pypdf` layout mode (the app's parser) unless a row says otherwise.

A run is **clean** when the vendor matches, the tax ID matches (where the quote prints one), no
optional or alternative row is included, and the line totals equal the base offer's lines.
Cells are clean runs out of the runs per quote.

## Starting point: `gpt-4o-mini` fails two quotes

- **4120:** includes the optional $430 vertical logo.
- **Apple (2214703918):** returns the buyer, Lio Technologies, as the vendor.

## 1. Temperature does not matter

`gpt-4o-mini`, 6 runs per quote. Scored on vendor, tax ID and excluded rows only; the line-total check
was added afterwards.

| Temperature | 4120 | OF2312380 | A0492/23 | Apple | Hartwell |
|---|---|---|---|---|---|
| 0.3 | 0/6 | 6/6 | 6/6 | 0/6 | 6/6 |
| 0 | 0/6 | 6/6 | 6/6 | 0/6 | 6/6 |

The failures are deterministic, not sampling noise.

## 2. Transcription does not fix both failures

`gpt-4o-mini`, temperature 0.

| Text source | Runs | 4120 | OF2312380 | A0492/23 | Apple | Hartwell |
|---|---|---|---|---|---|---|
| pypdf layout (app) | 8 | 0/8 | 8/8 | 8/8 | 0/8 | 8/8 |
| Poppler `-layout` | 8 | 0/8 | 8/8 | 8/8 | 0/8 | 8/8 |
| Poppler reading order | 8 | 0/8 | 1/8 | 3/8 | 0/8 | 8/8 |
| pypdf default (reading order) | 4 | 0/4 | 4/4 | 1/4 | 4/4 | 4/4 |
| pypdf default + layout in one prompt | 4 | 0/4 | 3/4 | 4/4 | 4/4 | 4/4 |

- Poppler's layout mode reproduces `pypdf` layout exactly.
- Poppler reading order adds errors: invalid JSON, wrong line totals, a wrong tax ID.
- Reading order fixes Apple because layout mode puts the "Prepared by" label rows away from its
  cell, but it drops the transport line on A0492. Each source trades one failure for another.
- No source fixes 4120. Its optional logo is labelled by an unpriced "Alternative" row and an
  `(Alt.)` marker several lines away from the priced row.

All rows in this table include the line-total check.

## 3. A stronger model fixes both

`pypdf` layout, temperature 0.

| Model | Runs | 4120 | OF2312380 | A0492/23 | Apple | Hartwell |
|---|---|---|---|---|---|---|
| gpt-4o-mini | 8 | 0/8 | 8/8 | 8/8 | 0/8 | 8/8 |
| gpt-4o | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| gpt-4.1 | 3 | 3/3 | 0/3 | 3/3 | 3/3 | 3/3 |
| **gpt-4.1-mini** | 8 | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 |

`gpt-4.1` picked the buyer as vendor and added the shipping charge as a line on OF2312380.
`gpt-4.1-mini` was also clean in an earlier 3-run pass, so 55 of 55 runs overall.
The app now defaults to `gpt-4.1-mini` at temperature 0.

## Not tested

- Tesseract OCR or a vision model through extraction. All five samples have a text layer, so OCR only
  matters for scanned PDFs, which the app does not handle (extraction fails visibly and the requester
  types the request).
- Cost and latency of `gpt-4.1-mini` against `gpt-4o-mini`.
- Rarer misses: 8 runs per quote will not catch them.
- The browser benchmark with the new model; these runs call the extraction code directly.
