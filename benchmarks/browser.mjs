import { expect } from '@playwright/test';

export async function signIn(page, email = 'requester@acme.com') {
  await page.goto('/sign-in');
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Password', { exact: true }).fill('demo1234');
  await page.getByRole('button', { name: 'Sign In', exact: true }).click();
  await expect(page, `Sign in with the seeded account ${email}`).toHaveURL(/\/dashboard\/?$/);
}

export async function openRequestForm(page) {
  await page.goto('/dashboard/new-request');
  await expect(page.getByRole('heading', { name: 'New Procurement Request' })).toBeVisible();
}

export const titleField = (page) => page.getByLabel(/title \/ short description/i);
export const vendorField = (page) => page.getByLabel(/vendor name/i);
export const groupField = (page) => page.getByRole('combobox', { name: /commodity group/i })
  .or(page.locator('form select').filter({ has: page.getByRole('option', { name: 'Select a commodity group' }) }));
export const orderLineHeading = (page) => page.getByRole('heading', { name: /^Line \d+$/ });
export const orderLineField = (line, label) => line.getByText(label, { exact: true }).locator('..').locator('input');

export async function uploadQuote(page, file, name) {
  const upload = page.locator('form input[type=file]');
  await upload.setInputFiles(file);
  await expect(page.getByText(name, { exact: true })).toBeVisible({ timeout: 120_000 });
  await expect(upload).toBeEnabled();

  const notices = await page.locator('main form').locator('..').locator(':scope > div').allInnerTexts();
  const vendor = await vendorField(page).inputValue();
  expect(vendor, `Upload did not populate a vendor. Form messages: ${notices.join('\n')}`).not.toBe('');
}

export async function readQuoteForm(page) {
  const rows = await orderLineHeading(page).all();
  const lines = await Promise.all(rows.map(async (heading) => {
    const row = heading.locator('../..');
    const [description, unitPrice, quantity, unit, total] = await Promise.all([
      orderLineField(row, 'Description').inputValue(),
      orderLineField(row, 'Unit Price ($)').inputValue(),
      orderLineField(row, 'Amount').inputValue(),
      orderLineField(row, 'Unit').inputValue(),
      row.getByText('Total:', { exact: true }).locator('..').innerText(),
    ]);
    return { description, unitPrice, quantity, unit, total: total.replace(/^Total:\s*/, '') };
  }));
  return {
    title: await titleField(page).inputValue(),
    vendor: await vendorField(page).inputValue(),
    taxId: await page.getByLabel('Tax ID', { exact: true }).inputValue(),
    department: await page.getByLabel('Department', { exact: true }).inputValue(),
    total: (await page.getByText('Total Cost', { exact: true }).locator('..').innerText())
      .replace(/^Total Cost\s*/, ''),
    lines,
  };
}

export async function addManualLine(page, { description, unitPrice, quantity = 1, unit = 'piece' }) {
  await page.getByRole('button', { name: /add line/i }).click();
  const line = orderLineHeading(page).last().locator('../..');
  await orderLineField(line, 'Description').fill(description);
  if (unitPrice !== undefined) await orderLineField(line, 'Unit Price ($)').fill(String(unitPrice));
  await orderLineField(line, 'Amount').fill(String(quantity));
  await orderLineField(line, 'Unit').fill(unit);
}

export async function selectedGroup(page) {
  return groupField(page).evaluate((select) => select.selectedOptions[0]?.value
    ? select.selectedOptions[0].textContent.trim()
    : '');
}

export const groupLabel = (group) =>
  new RegExp(`(?:^|\\s+[-–—·]\\s+)${group}(?:$|\\s+[-–—·]\\s+)`, 'i');

export async function createRequest(page, title) {
  await page.getByLabel(/requestor name/i).fill('Case Benchmark');
  await titleField(page).fill(title);
  await page.getByRole('button', { name: 'Create Request' }).click();
  const detailUrl = /\/dashboard\/requests\/[^/?#]+/;
  await expect(page).toHaveURL(/\/dashboard\/requests(?:\/[^/?#]+)?\/?$/);
  if (!detailUrl.test(page.url())) {
    await page.getByRole('row').filter({ has: page.getByRole('cell', { name: title, exact: true }) })
      .getByRole('link', { name: 'View' }).click();
  }
  await expect(page).toHaveURL(detailUrl);
  await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible();
  return page.url();
}

// Render fixed synthetic quote text as a real PDF, then upload through the app.
export async function makeQuotePdf(browser, name, description, price, unit, vendor = 'Benchmark Supply Company') {
  const document = await browser.newPage();
  try {
    await document.setContent('<main style="font: 16px/2 sans-serif; white-space: pre-wrap"></main>');
    await document.locator('main').evaluate((element, lines) => {
      element.textContent = lines.join('\n');
    }, [
      vendor,
      'Vendor quotation | Reference BENCH-100',
      'Prepared for: Purchasing',
      'Tax ID: 00-0000001 (synthetic)',
      '',
      'Description | Quantity | Unit | Unit Price (USD) | Extended Price (USD)',
      `${description} | 1 | ${unit} | ${price} | ${price}`,
      '',
      `Grand total (USD): ${price}`,
    ]);
    return { name, mimeType: 'application/pdf', buffer: await document.pdf({ format: 'Letter' }) };
  } finally {
    await document.close();
  }
}

export async function attachJson(testInfo, name, body) {
  await testInfo.attach(name, { body: JSON.stringify(body, null, 2), contentType: 'application/json' });
}
