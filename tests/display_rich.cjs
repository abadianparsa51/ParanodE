const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8830';
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    const project = await (
      await page.request.post(base + '/api/projects/new', { data: {} })
    ).json();
    project.modules = ['ina219-adafruit', 'ssd1306-adafruit-326', 'st7735r-adafruit-358'];
    project.rules = [];
    project.wiring = {};
    const saved = await (
      await page.request.post(base + '/api/projects/save', { data: project })
    ).json();
    await page.goto(base + '/#display');
    await page.getByLabel('Display panel').selectOption('ssd1306-adafruit-326');
    await page.getByRole('button', { name: 'Text widget', exact: true }).click();
    await page.getByLabel('Text', { exact: true }).fill('POWER');
    await page.getByLabel('Font', { exact: true }).selectOption('compact');
    await page.getByLabel('Y', { exact: true }).fill('0');
    await page.getByRole('button', { name: 'Rectangle widget', exact: true }).click();
    await page.getByLabel('Filled', { exact: true }).check();
    await page.getByRole('button', { name: 'Line widget', exact: true }).click();
    await page.getByRole('button', { name: 'Ellipse widget', exact: true }).click();
    await page.getByRole('button', { name: 'Gauge bar widget', exact: true }).click();
    await page.getByRole('button', { name: 'Sensor widget', exact: true }).click();
    await page.getByLabel('Y', { exact: true }).fill('40');
    await page.getByLabel('Live preview', { exact: true }).check();
    await page.getByRole('status').filter({ hasText: 'Matching runtime unavailable' }).waitFor();
    assert.ok(await page.locator('pa-display-designer svg text').filter({ hasText: '?' }).count());
    await page.route('**/api/display/preview', (route) =>
      route.fulfill({ json: { matched: true, values: { 'ina219-adafruit': 1.25 } } }),
    );
    await page.getByRole('status').filter({ hasText: 'Live runtime values' }).waitFor();
    await page.locator('pa-display-designer svg text').filter({ hasText: '1.25' }).waitFor();
    await page.waitForTimeout(900);
    const restored = (await (await page.request.get(base + '/api/projects')).json()).find(
      (p) => p.id === saved.id,
    );
    const widgets = restored.displayDesigns['ssd1306-adafruit-326'].screens[0].widgets;
    assert.equal(widgets.length, 6);
    assert.equal(widgets[0].font, 'compact');
    assert.equal(widgets[1].filled, true);
    await page.reload();
    await page.getByLabel('Display panel').selectOption('ssd1306-adafruit-326');
    assert.equal(await page.locator('pa-display-designer svg [data-widget]').count(), 6);
    assert.equal(
      await page.locator('pa-display-designer svg').getAttribute('viewBox'),
      '0 0 128 64',
    );
    assert.deepEqual(errors, []);
    console.log(
      'Rich displays: OLED panel, fonts, shapes, bars, unavailable/live preview fixtures and persistence passed',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
