const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8822';

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    const project = await (
      await page.request.post(base + '/api/projects/new', { data: { template: 'proximity-led' } })
    ).json();
    project.modules = ['neo-6m', 'led'];
    project.rules[0].source = 'neo-6m';
    project.rules[0].threshold = 1;
    await page.request.post(base + '/api/projects/save', { data: project });
    await page.goto(base + '/#scenario');
    const where = page.locator('.where-zone').first();
    await page
      .locator('.toolbox-block')
      .filter({ hasText: /^GPS altitude$/ })
      .dragTo(where.locator('.block-toolbar').first());
    await where.getByLabel('Threshold', { exact: false }).fill('1500');
    await where.getByLabel('Comparison').selectOption('gte');
    const release = page.locator('.release-zone').first();
    await release.locator('select').first().selectOption('condition');
    await release.getByLabel('Sensor').selectOption('neo-6m.fix');
    await release.getByLabel('Threshold', { exact: false }).fill('1');
    await release.getByLabel('Comparison').selectOption('lt');
    await page.waitForTimeout(800);
    const saved = (await (await page.request.get(base + '/api/projects')).json())[0];
    assert.equal(saved.rules[0].composer.where.source, 'neo-6m.altitude');
    assert.equal(saved.rules[0].composer.release.when.source, 'neo-6m.fix');
    const response = await page.request.post(base + '/api/simulate', {
      data: {
        project: saved,
        duration: 600,
        inputs: [
          { at: 0, sensor: 'neo-6m.altitude', value: 1600 },
          { at: 0, sensor: 'neo-6m.fix', value: 1 },
          { at: 201, sensor: 'neo-6m.fix', value: 0 },
        ],
      },
    });
    assert.ok(response.ok(), await response.text());
    const result = await response.json();
    assert.equal(result.trace[1].outputs.led, 1);
    assert.equal(result.trace.at(-1).outputs.led, null);
    await page.getByRole('link', { name: 'Simulation Studio' }).click();
    assert.ok(await page.locator('select option[value="neo-6m.altitude"]').count());
    assert.deepEqual(errors, []);
    console.log(
      'GPS named metric drag, stop condition, autosave and simulation selector verified.',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
