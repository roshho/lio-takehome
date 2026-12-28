import { randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { errors, expect, test } from '@playwright/test';
import {
  addManualLine, attachJson, createRequest, groupField, groupLabel, makeQuotePdf,
  openRequestForm, orderLineField, orderLineHeading, selectedGroup, signIn, titleField,
  uploadQuote, vendorField,
} from './browser.mjs';

const uniqueTitle = (title) => `[Case benchmark ${randomUUID().slice(0, 8)}] ${title}`;
const baselinePath = process.env.LIO_BENCHMARK_COMMODITY_BASELINE;

test('@smoke the Acme requester can open a blank request', async ({ page }) => {
  await signIn(page);
  await openRequestForm(page);
  await expect(vendorField(page)).toHaveValue('');
  await expect(page.locator('form input[type=file]')).toBeEnabled();
  await expect(groupField(page).getByRole('option', { name: /Electrical Engineering/ }).first()).toHaveCount(1);
});

test('@smoke a double click saves one request with the typed fractional quantity', async ({ page }) => {
  await signIn(page);
  await openRequestForm(page);
  const title = uniqueTitle('Fractional quantity');
  await page.getByLabel(/requestor name/i).fill('Case Benchmark');
  await titleField(page).fill(title);
  await vendorField(page).fill('Benchmark Supply Company');
  await groupField(page).selectOption({ index: 1 });
  await addManualLine(page, { description: 'Nylon cable sleeve', unitPrice: 20, unit: 'meter' });
  const line = orderLineHeading(page).last().locator('../..');
  const amount = orderLineField(line, 'Amount');
  await amount.clear();
  await amount.pressSequentially('0.5');
  await expect(amount).toHaveValue('0.5');
  await expect(line.getByText('$10.00', { exact: true })).toBeVisible();

  const submit = page.getByRole('button', { name: 'Create Request' });
  await submit.dblclick();
  await expect(submit).toBeDisabled();
  await expect(page).toHaveURL(/\/dashboard\/requests\/?$/);
  const row = page.getByRole('row').filter({ has: page.getByRole('cell', { name: title, exact: true }) });
  await expect(row).toHaveCount(1);
  await row.getByRole('link', { name: 'View' }).click();
  await expect(page.getByText('0.5 meter × $20.00', { exact: true })).toBeVisible();
});

// Ground truth from backend/app/data/articles.py. The supplied catalog belongs to Acme.
const dock = { article: 'HUD-00001', description: 'Docking station USB-C, dual 4K', vendor: 'Hudson Systems Inc.', usd: 314 };
const dockMatch = /HUD-00001|Docking station USB-C, dual 4K/i;
const dockSuggestion = (page) => page.getByText(dockMatch).filter({ visible: true });

async function enterDock(page) {
  await openRequestForm(page);
  if (process.env.LIO_BENCHMARK_CATALOG_INPUT === 'pdf') {
    const name = 'catalog-dock.pdf';
    const file = await makeQuotePdf(page.context().browser(), name,
      `${dock.article} ${dock.description}`, '389.00', 'piece', dock.vendor);
    await uploadQuote(page, file, name);
    return;
  }
  await vendorField(page).fill(dock.vendor);
  await titleField(page).fill('USB-C dual 4K docking station');
  await addManualLine(page, { description: dock.description, quantity: 2 });
}

test('@catalog Acme sees the matched article and its negotiated unit price', async ({ page }, testInfo) => {
  await signIn(page);
  await enterDock(page);

  const price = new RegExp(String.raw`(?:USD\s*\$?|\$)\s*${dock.usd}(?:\.00)?(?![\d.])`, 'i');
  let resultText;
  await expect.poll(async () => {
    const contexts = await dockSuggestion(page).evaluateAll((matches) => matches.flatMap((match) => {
      const text = [];
      for (let element = match; element && !['FORM', 'MAIN', 'BODY'].includes(element.tagName);
        element = element.parentElement) {
        const contents = element.innerText;
        if (contents && contents.length <= 500) text.push(contents);
      }
      return text;
    }));
    resultText = contexts.find((context) => price.test(context));
    return resultText;
  }, { message: `Visible suggestion for ${dock.article} showing its negotiated price of $${dock.usd}` }).toBeDefined();
  await attachJson(testInfo, 'catalog suggestion', { expected: dock, observed: resultText });
});

test('@catalog Walmart does not see the Acme article suggestion', async ({ page }) => {
  await signIn(page, 'admin@walmart.com');
  await enterDock(page);

  // Allow a debounced or asynchronous suggestion to appear before judging its absence.
  let appeared = false;
  try {
    await dockSuggestion(page).first().waitFor({ state: 'visible', timeout: 3_000 });
    appeared = true;
  } catch (error) {
    if (!(error instanceof errors.TimeoutError)) throw error;
  }
  expect(appeared, 'Acme article visible in Walmart').toBe(false);
});

const commodityCases = [
  { key: 'cable-ties', item: 'Nylon cable ties, 8 inch, 100-pack', price: '18.00', unit: 'pack', group: 'Electrical Engineering' },
  { key: 'printer-toner', item: 'Black laser printer toner cartridge', price: '86.00', unit: 'piece', group: 'IT Hardware' },
  { key: 'software-subscription', item: 'Small software subscription, 2 seats, monthly', price: '24.00', unit: 'subscription', group: 'Office Supplies' },
];

test('@settings an admin can change a booking rule and use it on the next quote', async ({ page, browser }) => {
  const id = randomUUID().slice(0, 8);
  await page.goto('/sign-up');
  await page.getByLabel('Full Name').fill('Case Benchmark');
  await page.getByLabel('Email', { exact: true }).fill(`booking-${id}@example.com`);
  await page.getByLabel('Password', { exact: true }).fill('demo1234');
  await page.getByRole('button', { name: 'Continue' }).click();
  await page.getByLabel('Organization Name').fill(`Booking Benchmark ${id}`);
  await page.getByRole('button', { name: 'Complete Setup' }).click();
  await expect(page).toHaveURL(/\/dashboard\/?$/);

  await page.getByRole('link', { name: 'Organization', exact: true }).click();
  const settings = page.getByRole('button', { name: 'Settings', exact: true });
  const editor = page.getByRole('region', { name: 'Booking Rules' });
  await settings.click();
  await editor.getByRole('button', { name: 'Add rule' }).click();
  const rule = editor.getByRole('group', { name: 'Rule 1' });
  const pattern = rule.getByLabel('Match pattern');
  const group = rule.getByLabel('Commodity group');
  const save = editor.getByRole('button', { name: 'Save booking rules' });

  await pattern.fill('(');
  await group.selectOption('Electrical Engineering');
  await save.click();
  await expect(editor.getByRole('alert')).toContainText('invalid regular expression');
  await expect(group).toHaveValue('Electrical Engineering');

  await pattern.fill('toner');
  await rule.getByLabel('Total below ($)').fill('100');
  await save.click();
  await expect(editor.getByRole('status')).toHaveText('Booking rules saved.');
  await page.reload();
  await settings.click();
  await expect(pattern).toHaveValue('toner');
  await expect(group).toHaveValue('Electrical Engineering');
  await expect(rule.getByLabel('Total below ($)')).toHaveValue('100');

  await group.selectOption('Office Equipment');
  await save.click();
  await expect(editor.getByRole('status')).toHaveText('Booking rules saved.');
  await openRequestForm(page);
  const toner = commodityCases.find(({ key }) => key === 'printer-toner');
  const filename = `${toner.key}.pdf`;
  await uploadQuote(page, await makeQuotePdf(browser, filename, toner.item, toner.price, toner.unit), filename);
  await expect.poll(() => selectedGroup(page)).toMatch(groupLabel('Office Equipment'));

  await page.getByRole('link', { name: 'Organization', exact: true }).click();
  await settings.click();
  await rule.getByRole('button', { name: 'Remove rule 1' }).click();
  await save.click();
  await expect(editor.getByRole('status')).toHaveText('Booking rules saved.');
  await page.reload();
  await settings.click();
  await expect(editor.getByText('No booking rules configured.')).toBeVisible();
});

for (const item of commodityCases) {
  test(`@commodity Acme books ${item.key} under ${item.group}`, async ({ page, browser }, testInfo) => {
    await signIn(page);
    await openRequestForm(page);
    const name = `${item.key}.pdf`;
    await uploadQuote(page, await makeQuotePdf(browser, name, item.item, item.price, item.unit), name);
    let selected;
    try {
      await expect.poll(async () => {
        selected = await selectedGroup(page);
        return selected;
      }, {
        message: `Expected the app to select ${item.group} based on the uploaded purchase`,
      }).toMatch(groupLabel(item.group));
    } finally {
      await attachJson(testInfo, 'extracted commodity group', { input: item.item, expected: item.group, selected });
    }
    const title = uniqueTitle(item.item);
    const url = await createRequest(page, title);
    await page.reload();
    await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible();
    const booking = page.locator('dt').filter({ hasText: /^Commodity Group$/ }).locator('..').locator('dd');
    await expect(booking, `Expected the saved request to display ${item.group}`).toHaveText(groupLabel(item.group));
    const booked = await booking.innerText();
    await attachJson(testInfo, 'booked commodity group', { input: item.item, selected, booked, url });
  });

  test(`@tenant-control Walmart classification observation for ${item.key}`, async ({ page, browser }, testInfo) => {
    await signIn(page, 'admin@walmart.com');
    await openRequestForm(page);
    const name = `${item.key}.pdf`;
    await uploadQuote(page, await makeQuotePdf(browser, name, item.item, item.price, item.unit), name);
    const observed = await selectedGroup(page);
    await attachJson(testInfo, 'Walmart commodity group to compare with starter', { key: item.key, input: item.item, observed });
    if (baselinePath) {
      const expected = JSON.parse(readFileSync(baselinePath, 'utf8'))[item.key];
      expect(typeof expected, `Baseline needs a string value for ${item.key}`).toBe('string');
      expect(observed, 'Walmart group matches the recorded starter selection').toBe(expected);
    } else {
      testInfo.annotations.push({ type: 'observation', description: 'Set LIO_BENCHMARK_COMMODITY_BASELINE to compare with the starter.' });
    }
  });
}

for (const { price, pending } of [
  { price: 1999.99, pending: false },
  { price: 2000, pending: true },
  { price: 2000.01, pending: true },
]) {
  test(`@bonus $${price.toFixed(2)} ${pending ? 'requires approval' : 'skips approval'}`, async ({ page, browser }, testInfo) => {
    test.skip(process.env.LIO_BENCHMARK_BONUS !== '1', 'Optional requirement. Set LIO_BENCHMARK_BONUS=1 to check it.');
    await signIn(page);
    await openRequestForm(page);
    await vendorField(page).fill('Benchmark Supply Company');
    await addManualLine(page, { description: 'Office worktable', unitPrice: price });
    // This test isolates the approval threshold from automatic classification.
    const officeEquipment = groupField(page).locator('option').filter({ hasText: / - Office Equipment$/ }).first();
    const officeEquipmentLabel = (await officeEquipment.textContent()).trim();
    await groupField(page).selectOption({ label: officeEquipmentLabel });

    const title = uniqueTitle(`Approval boundary ${price.toFixed(2)}`);
    const url = await createRequest(page, title);
    const currency = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(price);
    const detailsTotal = page.locator('dt').filter({ hasText: /^Total Cost$/ }).locator('..').locator('dd');
    await expect(detailsTotal).toHaveText(currency);

    const buyer = await browser.newPage({ baseURL: testInfo.project.use.baseURL });
    try {
      await signIn(buyer, 'buyer@acme.com');
      await buyer.goto(url);
      const heading = buyer.getByRole('heading', { name: title, exact: true });
      await expect(heading).toBeVisible();
      const header = heading.locator('..');
      const approve = buyer.getByRole('button', { name: 'Approve', exact: true });
      const approvalStatus = await header.innerText();
      await buyer.goto('/dashboard/approvals');
      const queue = buyer.getByRole('heading', { name: /^Pending \(/ }).locator('../..');
      await expect(queue).toBeVisible();
      const entry = queue.getByText(title, { exact: true });
      if (pending) {
        await expect.soft(entry, 'Buyer pending queue entry').toBeVisible();
      } else {
        await expect.soft(entry, 'Buyer pending queue excludes bypassed request').toHaveCount(0);
      }

      await buyer.goto(url);
      await expect(heading).toBeVisible();
      if (pending) {
        await expect.soft(header.getByText('Pending', { exact: true })).toBeVisible();
        await expect(approve, 'Buyer can approve a request at or above the threshold').toBeEnabled();
        await approve.click();
        await expect(header.getByText('Approved', { exact: true })).toBeVisible();
      } else {
        await expect.soft(header.getByText(/^(?:auto.?approved|approved|skipped|approval not required|no approval required)$/i)).toBeVisible();
        await expect.soft(approve, 'Buyer has no approval action for a bypassed request').toHaveCount(0);
      }
      await attachJson(testInfo, 'approval case', { title, url, currency, approvalStatus });
    } finally {
      await buyer.close();
    }
  });
}
