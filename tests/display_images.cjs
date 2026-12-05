const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8828';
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
    const canvas = page.getByRole('group', { name: 'Display layout preview' });
    await canvas.evaluate((el) => el.scrollIntoView({ block: 'center' }));
    await page
      .getByRole('button', { name: 'Battery icon' })
      .dragTo(canvas, { targetPosition: { x: 250, y: 350 } });
    await page.getByRole('button', { name: 'Location icon' }).click();
    const png = await page.evaluate(() => {
      const image = document.createElement('canvas');
      image.width = image.height = 2;
      const context = image.getContext('2d');
      context.fillStyle = '#000000';
      context.fillRect(0, 0, 2, 2);
      context.fillStyle = '#ffffff';
      context.fillRect(0, 0, 1, 1);
      context.fillRect(1, 1, 1, 1);
      return image.toDataURL('image/png').split(',')[1];
    });
    await page.getByLabel('Image format').selectOption('mono');
    await page
      .getByLabel('Import image')
      .setInputFiles({
        name: 'checker.png',
        mimeType: 'image/png',
        buffer: Buffer.from(png, 'base64'),
      });
    await page.waitForTimeout(300);
    await page.getByLabel('Image format').selectOption('rgb565');
    await page
      .getByLabel('Import image')
      .setInputFiles({
        name: 'color-checker.png',
        mimeType: 'image/png',
        buffer: Buffer.from(png, 'base64'),
      });
    await page.waitForTimeout(900);
    const saved = (await (await page.request.get(base + '/api/projects')).json())[0];
    const widgets = saved.displayDesigns['st7735r-adafruit-358'].screens[0].widgets;
    const images = widgets.filter((widget) => widget.type === 'bitmap');
    assert.equal(images.length, 4);
    assert.equal(images[2].data, '90');
    assert.equal(images[2].width, 2);
    assert.equal(images[2].height, 2);
    assert.equal(images[3].format, 'rgb565');
    assert.equal(images[3].data, 'ffff00000000ffff');
    const validation = await (
      await page.request.post(base + '/api/validate', { data: saved })
    ).json();
    assert.deepEqual(validation.errors, []);
    await page.reload();
    await canvas.waitFor();
    assert.equal(await page.locator('[data-widget]').count(), widgets.length);
    const generated = await page.request.post(base + '/api/ide/generated', { data: saved });
    assert.ok(generated.ok(), await generated.text());
    const code = await generated.text();
    assert.ok(code.includes('0x90') && code.includes('0xffff'));
    assert.deepEqual(errors, []);
    console.log(
      'Icon drag, PNG decoding/monochrome conversion, bitmap persistence and generated firmware verified.',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
