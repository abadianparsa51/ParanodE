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
    project.modules = [
      'switch-spst',
      'rocker-spdt',
      'pec11r-4215f-s0024',
      'joystick-dual10k',
      'tactile-button',
      'led',
    ];
    project.rules = [
      {
        source: 'pec11r-4215f-s0024.delta',
        op: 'gte',
        threshold: 1,
        target: 'led',
        value: 1,
        holdMs: 0,
      },
    ];
    const saved = await (
      await page.request.post(base + '/api/projects/save', { data: project })
    ).json();
    await page.goto(base + '/#wiring');
    await page.getByLabel('X centre ADC count', { exact: true }).fill('2050');
    await page.waitForTimeout(800);
    const current = (await (await page.request.get(base + '/api/projects')).json()).find(
      (p) => p.id === saved.id,
    );
    assert.equal(current.hardwareSettings['joystick-dual10k'].xCentre, 2050);
    assert.deepEqual(current.confirmations, []);
    await page.goto(base + '/#scenario');
    await page
      .locator('.toolbox-block')
      .filter({ hasText: /^Encoder clockwise event$/ })
      .waitFor();
    await page
      .locator('.toolbox-block')
      .filter({ hasText: /^Button triple press event$/ })
      .waitFor();
    await page
      .locator('.toolbox-block')
      .filter({ hasText: /^Joystick Y axis$/ })
      .waitFor();
    await page.goto(base + '/#commission');
    const reset = page.getByRole('button', { name: 'Reset and verify device' });
    await reset.waitFor();
    assert.equal(await reset.isDisabled(), true);
    await page.getByLabel('The connected circuit can safely restart.').check();
    assert.equal(await reset.isDisabled(), true);
    assert.deepEqual(errors, []);
    console.log(
      'Controls: calibration persistence, named gestures/axes and disconnected reset guard passed',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
