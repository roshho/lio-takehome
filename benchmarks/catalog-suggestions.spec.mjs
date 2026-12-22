import { expect, test } from '@playwright/test';
import {
  addManualLine, makeQuotePdf, openRequestForm, orderLineField, orderLineHeading, signIn, uploadQuote,
  vendorField,
} from './browser.mjs';

// Ground truth from backend/app/data/articles.py (Acme's catalog). Needs the app's real embeddings.
const DUAL_4K = 'Docking station USB-C, dual 4K';
const THUNDERBOLT = 'Docking station Thunderbolt 4';
const USB_C_90W = 'Docking station USB-C, 90 W PD';
const I5_LAPTOP = 'Business laptop 14" i5 / 16 GB / 512 GB SSD';
const I7_LAPTOP = 'Business laptop 14" i7 / 32 GB / 1 TB SSD';

const panel = (page) => page.getByRole('region', { name: 'Catalog suggestions' });
const rows = (page) => panel(page).getByRole('listitem');
const line = (page) => orderLineHeading(page).last().locator('../..');
const descriptionField = (page) => orderLineField(line(page), 'Description');

async function showAll(page, total) {
  for (let shown = 5; shown < total; shown += 5) {
    await panel(page).getByRole('button', { name: /show more/i }).click();
    await expect(rows(page)).toHaveCount(Math.min(shown + 5, total));
  }
}

async function startLine(page, description = '') {
  await openRequestForm(page);
  await addManualLine(page, { description });
}

test.describe('@suggestions Acme requester', () => {
  test.beforeEach(async ({ page }) => signIn(page));

  test('broad text lists every plausible article and added specs narrow it', async ({ page }) => {
    await startLine(page, 'dock');
    await expect(panel(page)).toContainText(/22 catalog matches/);
    await showAll(page, 22);
    for (const description of [DUAL_4K, THUNDERBOLT, USB_C_90W]) {
      await expect(panel(page).getByText(description).first()).toBeVisible();
    }

    await descriptionField(page).fill('dock USB-C dual 4K');
    await expect(panel(page)).toContainText(/10 catalog matches/);
    await expect(panel(page).getByText(DUAL_4K).first()).toBeVisible();
    // results from the previous query are replaced, not appended
    await expect(panel(page).getByText(THUNDERBOLT)).toHaveCount(0);
    await expect(panel(page).getByText(USB_C_90W)).toHaveCount(0);
  });

  test('a typo and a synonym still find the right article, and explicit specs exclude the rest', async ({ page }) => {
    await startLine(page, 'USB-C dual 4K dokcing station');
    await expect(panel(page).getByText(/HUD-00001/).first()).toBeVisible();
    await expect(panel(page).getByText(THUNDERBOLT)).toHaveCount(0);
    await expect(panel(page).getByText(USB_C_90W)).toHaveCount(0);

    await descriptionField(page).fill('14-inch business notebook i5 16 GB 512 GB solid-state drive');
    await expect(panel(page).getByText(/HUD-00004/).first()).toBeVisible();
    await expect(panel(page).getByText(I5_LAPTOP).first()).toBeVisible();
    await expect(panel(page).getByText(I7_LAPTOP)).toHaveCount(0);
    await expect(panel(page).getByText(DUAL_4K)).toHaveCount(0);
  });

  test('an article number shows the negotiated price and supplier', async ({ page }) => {
    await startLine(page, 'hud-00001');
    await expect(rows(page)).toHaveCount(1);
    await expect(rows(page).first()).toContainText(/HUD-00001.*Hudson Systems Inc\..*\$314\.00 \/ piece/s);
  });

  test('every qualifying result is reachable through Show more', async ({ page }) => {
    await startLine(page, 'dock');
    await expect(panel(page)).toContainText(/22 catalog matches/);
    await expect(rows(page)).toHaveCount(5);
    const more = panel(page).getByRole('button', { name: /show more/i });
    for (const shown of [10, 15, 20, 22]) {
      await more.click();
      await expect(rows(page)).toHaveCount(shown);
    }
    await expect(more).toHaveCount(0);
  });

  test('the request vendor puts its own articles first', async ({ page }) => {
    await openRequestForm(page);
    await vendorField(page).fill('Hudson Systems Inc.');
    await addManualLine(page, { description: 'dock' });
    await expect(rows(page).first()).toContainText('Hudson Systems Inc.');
  });

  test('text with no catalog match says so without echoing the input', async ({ page }) => {
    await startLine(page, 'banana');
    await expect(panel(page)).toHaveCount(0);
    await expect(page.getByText('No catalog matches.')).toBeVisible();
  });

  test('an imported quote keeps its $389 price while showing the $314 negotiated price', async ({ page, browser }) => {
    await openRequestForm(page);
    const name = 'suggestion-dock.pdf';
    await uploadQuote(page, await makeQuotePdf(browser, name, `HUD-00001 ${DUAL_4K}`, '389.00', 'piece',
      'Hudson Systems Inc.'), name);

    await expect(rows(page).first()).toContainText(/HUD-00001.*\$314\.00 \/ piece/s);
    await expect(orderLineField(line(page), 'Unit Price ($)')).toHaveValue(/^389(\.00)?$/);
    await expect(page.getByText('Total Cost', { exact: true }).locator('..')).toContainText('$389.00');
  });
});

test('@suggestions Walmart cannot see Acme articles', async ({ page }) => {
  await signIn(page, 'admin@walmart.com');
  await startLine(page, 'hud-00001 dock');
  await expect(page.getByText('No catalog matches.')).toBeVisible();
  await expect(page.getByText(/HUD-00001|Docking station/)).toHaveCount(0);
});
