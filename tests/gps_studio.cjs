const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8820';
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    await page.goto(base + '/#gps');
    await page.getByRole('region', { name: 'GPS Studio window', exact: true }).waitFor();
    await page.getByRole('status').filter({ hasText: 'Module Missing' }).waitFor();
    await page.getByRole('button', { name: 'Select receiver' }).click();
    await page
      .locator('article')
      .filter({ hasText: 'NEO-6M / NEO-6MV2 GPS' })
      .getByRole('button', { name: 'Add to project' })
      .click();
    await page.getByRole('region', { name: 'GPS Studio window', exact: true }).waitFor();
    await page.getByRole('status').filter({ hasText: 'Module Installed' }).waitFor();
    const telemetry = page.getByRole('complementary', { name: 'Receiver telemetry' });
    assert.equal(await telemetry.locator('dd').filter({ hasText: '—' }).count(), 9);
    const event = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export recorded GPS' }).click();
    const downloaded = await event;
    const history = JSON.parse(await fs.readFile(await downloaded.path(), 'utf8'));
    assert.deepEqual(history.records, []);
    assert.equal(history.source, 'runtime serial GPS observations');
    await page.getByRole('button', { name: 'UART pins and baud' }).click();
    await page.getByLabel('GPS UART baud').selectOption({ label: '38400' });
    await page.waitForTimeout(700);
    const projects = await (await page.request.get(base + '/api/projects')).json();
    assert.equal(projects[0].hardwareSettings['neo-6m'].baud, 38400);
    await page.reload();
    assert.equal(
      await page.getByLabel('GPS UART baud').locator('option:checked').textContent(),
      '38400',
    );
    assert.deepEqual(errors, []);
    console.log(
      'GPS registry, automatic activation, missing/installed status, empty telemetry and persisted UART settings passed.',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
