import { randomUUID } from 'node:crypto';
import { expect, test } from '@playwright/test';
import { fileURLToPath } from 'node:url';
import { attachJson, createRequest, openRequestForm, orderLineHeading, readQuoteForm, selectedGroup, signIn, uploadQuote } from './browser.mjs';
import { quotes } from './quotes.mjs';

const normalized = (text) => text.toLowerCase().replace(/[^a-z0-9]/g, '');
const digits = (text) => text.replace(/\D/g, '');
const number = (text) => (text.trim() ? Number(text.replace(/[$,]/g, '')) : NaN);
const cents = (value) => Math.round(value * 100);

for (const quote of quotes) {
  test(`@extraction ${quote.id} populates source-backed quote fields`, async ({ page }, testInfo) => {
    await signIn(page);
    await openRequestForm(page);
    const source = fileURLToPath(new URL(`../data/quotes/${quote.file}`, import.meta.url));
    await uploadQuote(page, source, quote.file);
    const actual = await readQuoteForm(page);
    await attachJson(testInfo, 'quote fields shown in browser', {
      source: quote.file, evidence: quote.source, commodityGroup: await selectedGroup(page), ...actual,
    });

    expect.soft(quote.vendors.map(normalized), 'Vendor as printed on the quote').toContain(normalized(actual.vendor));
    expect.soft(actual.title, 'Title describes the main purchase').toMatch(quote.title);
    if (quote.taxId) {
      expect.soft(digits(actual.taxId), 'Vendor Tax ID').toBe(digits(quote.taxId));
    } else {
      expect.soft(actual.taxId.trim(), 'Tax ID is absent from the source').toMatch(/^(?:[-–—]|n\/?a|none|unknown|not (?:available|provided|found|specified))?$/i);
    }
    expect.soft(cents(number(actual.total)), 'Printed grand total in cents').toBe(cents(quote.total));

    const unmatched = [...actual.lines];
    for (const line of quote.lines) {
      // Find by description and prefer the matching extended price for similar lines.
      const candidates = unmatched.filter((item) => line.description.test(item.description));
      const match = candidates.find((item) => cents(number(item.total)) === cents(line.total)) ?? candidates[0];
      expect.soft(match, `Expected order line ${line.description}`).toBeDefined();
      if (!match) continue;
      unmatched.splice(unmatched.indexOf(match), 1);
      const label = match.description;
      expect.soft(number(match.quantity), `${label} quantity`).toBeCloseTo(line.quantity, 3);
      if (line.unit) expect.soft(match.unit.trim(), `${label} unit`).toMatch(line.unit);
      expect.soft(line.unitPrices.map(cents), `${label} unit price in cents`).toContain(cents(number(match.unitPrice)));
      expect.soft(cents(number(match.total)), `${label} extended price in cents`).toBe(cents(line.total));
      if (quote.exclude) expect.soft(label, 'Only the quoted base purchase is an order line').not.toMatch(quote.exclude);
    }

    const remainingCharges = quote.charges.flatMap(({ description, totals }) => totals.map((total) => ({ description, total })));
    for (const item of unmatched) {
      const charge = remainingCharges.findIndex(({ description, total }) =>
        description.test(item.description) && cents(total) === cents(number(item.total)));
      expect.soft(charge, `Unexpected extra line: ${item.description} (${item.total})`).toBeGreaterThanOrEqual(0);
      if (charge >= 0) remainingCharges.splice(charge, 1);
      if (quote.exclude) expect.soft(item.description, 'Alternatives and upsells are excluded').not.toMatch(quote.exclude);
    }
  });
}

test('@quote-edits preserves quoted charges and flags alternative items for review', async ({ page }) => {
  const [quote] = quotes;
  await signIn(page);
  await openRequestForm(page);
  await page.route('**/extraction', (route) => route.fulfill({ json: {
    success: true,
    data: {
      title: 'Moss art panel and logo', vendorName: quote.vendors[0], commodityGroupId: 15,
      totalCost: quote.total,
      orderLines: [
        { positionDescription: 'Moss art panel', unitPrice: 894.08, amount: 1, unit: 'piece', totalPrice: 715.26 },
        { positionDescription: 'Horizontal logo', unitPrice: 622, amount: 1, unit: 'piece', totalPrice: 622 },
      ],
    },
  } }));
  const source = fileURLToPath(new URL(`../data/quotes/${quote.file}`, import.meta.url));
  await uploadQuote(page, source, quote.file);
  await expect(page.getByText(/review which items belong in this request/i)).toBeVisible();
  const adjustment = page.getByLabel('Quote adjustment ($)');
  await expect(adjustment).toHaveValue('348.88');

  const logo = orderLineHeading(page).last().locator('../..');
  await logo.getByText('Description', { exact: true }).locator('..').locator('input').fill('Horizontal logo, corrected wording');
  expect((await readQuoteForm(page)).total).toBe('$1686.14');

  await logo.getByText('Amount', { exact: true }).locator('..').locator('input').fill('2');
  expect((await readQuoteForm(page)).total).toBe('$2308.14');

  await logo.getByRole('button', { name: 'Remove' }).click();
  expect((await readQuoteForm(page)).total).toBe('$1064.14');

  await adjustment.fill('50');
  expect((await readQuoteForm(page)).total).toBe('$765.26');

  await createRequest(page, `Adjusted quote ${randomUUID()}`);
  const savedTotal = page.getByText('Total Cost', { exact: true }).locator('..').locator('dd');
  await expect(savedTotal).toHaveText('$765.26');
});
