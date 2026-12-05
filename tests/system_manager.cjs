const assert = require('node:assert/strict');
const { readFile } = require('node:fs/promises');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');

const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8788';
const options = process.env.PAOS_BROWSER ? { executablePath: process.env.PAOS_BROWSER } : {};

(async () => {
  const browser = await chromium.launch(options);
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    await page.goto(base);
    await page.getByRole('link', { name: 'System Manager' }).click();
    await page.getByRole('heading', { name: 'System Manager' }).waitFor();
    const response = await page.request.get(base + '/api/system/status');
    assert.equal(response.ok(), true);
    const system = await response.json();
    assert.ok(system.distribution);
    await page.getByText(system.distribution, { exact: true }).waitFor();
    assert.equal((await page.request.get(base + '/api/system/unknown')).status(), 404);
    await page.getByRole('button', { name: 'Refresh' }).click();
    await page.getByText(/GET returned HTTP 404/).waitFor();
    await page.getByRole('heading', { name: 'Connections' }).waitFor();
    await page.getByRole('button', { name: 'Create backup' }).click();
    await page
      .getByRole('status')
      .getByText(/Saved .*\.zip/)
      .waitFor();
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      page.getByRole('link', { name: 'Download', exact: true }).first().click(),
    ]);
    const file = await readFile(await download.path());
    assert.equal(file.subarray(0, 4).toString('hex'), '504b0304');
    await page.setViewportSize({ width: 360, height: 740 });
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
      false,
    );
    await page.getByRole('button', { name: 'Board Manager' }).click();
    await page.getByRole('heading', { name: 'Board Manager' }).waitFor();
    assert.deepEqual(errors, []);
    console.log(
      'System Manager reported host status, refreshed, created and downloaded a ZIP, and fit a narrow viewport.',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
