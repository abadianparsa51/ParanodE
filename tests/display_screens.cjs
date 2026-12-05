const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8827';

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
    project.displayDesigns['st7735r-adafruit-358'].screens.push({
      name: 'Navigation',
      background: '#000000',
      widgets: [],
    });
    await page.request.post(base + '/api/projects/save', { data: project });
    await page.goto(base + '/#scenario');
    const then = page.locator('.then-zone').first();
    await page
      .locator('.toolbox-block')
      .filter({ hasText: /^Show TFT screen$/ })
      .dragTo(then.getByRole('heading', { name: 'THEN' }));
    await then.getByLabel(/^Screen/).selectOption({ label: 'Navigation' });
    await page.waitForTimeout(800);
    const saved = (await (await page.request.get(base + '/api/projects')).json())[0];
    assert.equal(saved.rules[0].composer.actions[1].target, 'st7735r-adafruit-358.screen');
    assert.equal(saved.rules[0].composer.actions[1].value, 1);
    const result = await page.request.post(base + '/api/simulate', {
      data: {
        project: saved,
        duration: 2000,
        inputs: [
          { at: 0, sensor: 'neo-6m.fix', value: 1 },
          { at: 201, sensor: 'neo-6m.fix', value: null },
        ],
      },
    });
    assert.ok(result.ok(), await result.text());
    const simulation = await result.json();
    assert.equal(simulation.trace[1].outputs['st7735r-adafruit-358.screen'], 1);
    assert.equal(simulation.trace.at(-1).outputs['st7735r-adafruit-358.screen'], null);
    await page.reload();
    assert.equal(
      await then
        .getByLabel(/^Screen/)
        .locator('option:checked')
        .textContent(),
      'Navigation',
    );
    assert.equal(await (await page.request.get(base + '/api/job')).json(), null);
    assert.deepEqual(errors, []);
    console.log(
      'Runtime screen action, named screen selection, autosave, simulation and RELEASE verified.',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
