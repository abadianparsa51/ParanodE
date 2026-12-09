const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8824';

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    const project = await (
      await page.request.post(base + '/api/projects/new', {
        data: { template: 'smart-gps-display' },
      })
    ).json();
    await page.request.post(base + '/api/projects/save', { data: project });
    await page.goto(base + '/#display');
    await page.getByRole('heading', { name: 'Display Designer', level: 2 }).waitFor();
    const original = await page.locator('[data-widget]').count();
    await page
      .getByRole('group', { name: 'Display layout preview' })
      .evaluate((el) => el.scrollIntoView({ block: 'center' }));
    await page
      .getByRole('button', { name: 'Text widget', exact: true })
      .dragTo(page.getByRole('group', { name: 'Display layout preview' }), {
        targetPosition: { x: 30, y: 380 },
      });
    assert.equal(await page.locator('[data-widget]').count(), original + 1);
    await page.getByLabel('Text', { exact: true }).fill('STATUS');
    await page.getByLabel('X', { exact: true }).fill('8');
    await page.getByLabel('Y', { exact: true }).fill('130');
    await page.getByRole('button', { name: 'Sensor widget', exact: true }).click();
    await page.getByLabel('Sensor binding').selectOption('neo-6m.altitude');
    await page.getByLabel('Prefix').fill('ALT:');
    await page.getByLabel('Y', { exact: true }).fill('145');
    await page.getByRole('button', { name: 'Add screen', exact: true }).click();
    await page.getByLabel('Screen name').fill('Secondary');
    await page.getByRole('button', { name: 'Text widget', exact: true }).click();
    await page.getByLabel('Text', { exact: true }).fill('SECOND');
    await page.waitForTimeout(800);
    await page.reload();
    await page.getByLabel('Screen name').waitFor();
    assert.equal(await page.getByLabel('Screen name').inputValue(), 'Secondary');
    await page
      .getByRole('combobox', { name: 'Screen', exact: true })
      .selectOption({ label: 'GPS Status' });
    await page.waitForTimeout(700);
    const saved = (await (await page.request.get(base + '/api/projects')).json())[0];
    const design = saved.displayDesigns['st7735r-adafruit-358'];
    assert.equal(design.screens.length, 2);
    assert.ok(design.screens[0].widgets.some((widget) => widget.source === 'neo-6m.altitude'));
    const validation = await (
      await page.request.post(base + '/api/validate', { data: saved })
    ).json();
    assert.deepEqual(validation.errors, []);
    const source = await page.request.post(base + '/api/ide/generated', { data: saved });
    assert.ok(source.ok(), await source.text());
    assert.ok((await source.text()).includes('ALT:'));
    assert.equal(await (await page.request.get(base + '/api/job')).json(), null);
    assert.deepEqual(errors, []);
    console.log(
      'Display text drag, sensor binding, multiple screens, persistence, validation and generated firmware verified.',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
