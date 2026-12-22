// Transcribed from data/quotes. The page references point to the source tables.
// Prices are in USD. An omitted unit means the document does not specify one.
const each = /^(?:ea\.?|each|pieces?|pcs\.?|items?|units?)$/i;
const squareFeet = /^(?:sq\.?\s*ft\.?|square (?:feet|foot)|ft²|ft2)$/i;
const linearFeet = /^(?:lin\.?\s*ft\.?|linear (?:feet|foot)|lin(?:ear)?\.?\s*feet)$/i;

export const quotes = [
  {
    id: '4120',
    file: 'QT-4120-Cust-14918.pdf',
    source: 'Page 1 items 2 and 3, discount and EIN. Page 2 grand total.',
    vendors: ['Greenmantle Moss Studio, LLC', 'Greenmantle Moss Studio'],
    title: /moss|art panel|logo/i,
    taxId: '85-3252405',
    total: 1686.14,
    lines: [
      { description: /moss.*panel/i, quantity: 1, unit: each, unitPrices: [894.08, 715.26], total: 715.26 },
      { description: /logo/i, quantity: 1, unit: each, unitPrices: [622], total: 622 },
    ],
    charges: [
      { description: /shipping|freight/i, totals: [215] },
      { description: /tax/i, totals: [115.34, 18.54, 133.88] },
    ],
    exclude: /vertical logo|logo.*vertical|alternative/i,
  },
  {
    id: 'OF2312380',
    file: 'QT-OF2312380-Cust-57692.pdf',
    source: 'Page 1 items 1–3 and grand total. Page 2 identifies Bloomcraft Interiors, Inc. in the terms.',
    vendors: ['verdeform', 'Bloomcraft Interiors, Inc.', 'Bloomcraft Interiors', 'verdeform (Bloomcraft Interiors, Inc.)'],
    title: /moss|greening|logo/i,
    taxId: null,
    total: 1413.10,
    lines: [
      { description: /forest.*ball|vf-cu-fb-sqf/i, quantity: 13.78, unit: squareFeet, unitPrices: [52], total: 716.56 },
      { description: /edge.*greening|vf-cu-et-fmlf/i, quantity: 15.75, unit: linearFeet, unitPrices: [7.65], total: 120.49 },
      { description: /acrylic|logo/i, quantity: 1, unit: each, unitPrices: [350], total: 350 },
    ],
    charges: [
      { description: /shipping|freight/i, totals: [113.85] },
      { description: /tax/i, totals: [102.38, 9.82, 112.20] },
    ],
    exclude: /moss duo|surcharge/i,
  },
  {
    id: 'A0492/23',
    file: 'QuoteA0492_23.Pdf',
    source: 'Page 1 item 1.1 and EIN. Page 2 item 1.2 and grand total. Items 1.1a and 1.1b are alternatives.',
    vendors: ['Hollis Greenscapes'],
    title: /moss|art panel/i,
    taxId: '94-1985704',
    total: 2042.15,
    lines: [
      { description: /moss.*panel/i, quantity: 1, unitPrices: [1560], total: 1560 },
      { description: /transport|packing|shipping|shiping|delivery/i, quantity: 1, unitPrices: [320], total: 320 },
    ],
    charges: [{ description: /tax/i, totals: [162.15] }],
    exclude: /ball moss only|forest moss throughout|alternative/i,
  },
  {
    id: '2214703918',
    file: 'Quote_1__Lio_Technologies_Inc__1x_MBA___2214703918.pdf',
    source: 'Page 1 Apple Business Team, Tax ID, MacBook Air row, eWaste fee and Total (USD).',
    vendors: ['Apple', 'Apple Inc.', 'Apple Business Team', 'Apple Store Business Team', 'Apple Union Square', 'Apple Business'],
    title: /macbook|laptop/i,
    taxId: '94-2404110',
    total: 1534.59,
    lines: [
      { description: /macbook air|z15s/i, quantity: 1, unitPrices: [1409.06], total: 1409.06 },
    ],
    charges: [
      { description: /tax/i, totals: [121.53] },
      { description: /ewaste|e-waste|recycling/i, totals: [4] },
    ],
  },
  {
    id: 'Q-HW-2026-041',
    file: 'Quote_Hartwell_Cleveland_ACME_Grinding_Machine.pdf',
    source: 'Page 1 vendor, items 1 and 2, and Total (gross). No vendor Tax ID appears on either page.',
    vendors: ['Hartwell Industrial Tools, Inc.', 'Hartwell Industrial Tools'],
    title: /grind/i,
    taxId: null,
    total: 18402.50,
    lines: [
      { description: /grinding machine|hw-gs\s*450/i, quantity: 1, unit: each, unitPrices: [15000], total: 15000 },
      { description: /delivery|install|commission/i, quantity: 1, unit: /^(?:lump[- ]sum|lot|flat fee|service|ls)$/i, unitPrices: [2000], total: 2000 },
    ],
    charges: [{ description: /tax/i, totals: [1402.50] }],
  },
];
