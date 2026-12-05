const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');

const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8809';
const options = process.env.PAOS_BROWSER ? { executablePath: process.env.PAOS_BROWSER } : {};

(async () => {
  const browser = await chromium.launch(options);
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    const post = async (path, data) => {
      const response = await page.request.post(base + '/api/' + path, { data });
      assert.ok(response.ok(), await response.text());
      return response.json();
    };
    const project = await post('projects/new', { template: 'button-knob-led' });
    project.modules.push('st7735r-adafruit-358');
    const saved = await post('projects/save', project);
    await page.goto(base + '/#wiring');
    const debounce = page.getByLabel('Debounce (milliseconds)');
    await debounce.fill('45');
    const polarity = page.getByLabel('Active polarity (0 low, 1 high)');
    await polarity.selectOption({ label: '1' });
    let current;
    for (let attempt = 0; attempt < 70; attempt++) {
      const projects = await (await page.request.get(base + '/api/projects')).json();
      current = projects.find((item) => item.id === saved.id);
      const profile = current.hardwareSettings?.['tactile-button'];
      if (profile?.debounceMs === 45 && profile.activeHigh === 1) break;
      await new Promise((resolve) => setTimeout(resolve, 150));
    }
    assert.deepEqual(current.hardwareSettings['tactile-button'], { debounceMs: 45, activeHigh: 1 });
    assert.deepEqual(current.confirmations, []);
    const result = await post('validate', current);
    const wiper = result.connections.find((wire) => wire.key === 'potentiometer-b10k.WIPER');
    assert.deepEqual(new Set(wiper.options), new Set([32, 33, 34, 35, 36, 39]));
    assert.equal(result.deployable, false);
    await page.getByRole('button', { name: 'Select Linear 10 kΩ potentiometer WIPER' }).click();
    assert.ok(
      await page
        .locator('.physical-pin[data-pin="D32"]')
        .evaluate(
          (pin) => pin.classList.contains('compatible') || pin.classList.contains('occupied'),
        ),
    );
    assert.equal(
      await page.locator('.physical-pin[data-pin="D25"]').getAttribute('aria-disabled'),
      'true',
    );
    await page.getByRole('link', { name: 'Scenario Studio' }).click();
    await page
      .locator('.toolbox-block')
      .filter({ hasText: /Set TFT backlight/ })
      .waitFor();
    await page
      .locator('.toolbox-block')
      .filter({ hasText: /Linear 10 kΩ potentiometer/ })
      .waitFor();
    await page.reload();
    assert.equal(await (await page.request.get(base + '/api/job')).json(), null);
    assert.deepEqual(errors, []);
    console.log(
      'Verified real module settings, ADC1 wiring guard, and the TFT and knob capability toolbox.',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
