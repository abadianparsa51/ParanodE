const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');

const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8776';
const options = process.env.PAOS_BROWSER ? { executablePath: process.env.PAOS_BROWSER } : {};

async function poll(check) {
  for (let tick = 0; tick < 70; tick++) {
    if (await check()) return;
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  throw new Error('Timed out waiting for workspace state');
}

(async () => {
  const browser = await chromium.launch(options);
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1080 } });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    const saved = async () => (await (await page.request.get(base + '/api/projects')).json())[0];
    const validate = async (project) =>
      await (await page.request.post(base + '/api/validate', { data: project })).json();
    await page.goto(base + '/#commission');
    await page.getByRole('heading', { name: 'Physical module checks' }).waitFor();
    await page.getByText('No supported USB serial interface', { exact: false }).waitFor();
    assert.equal(
      await page.getByRole('button', { name: 'Pulse LED for 500 ms' }).isDisabled(),
      true,
    );

    await page.getByRole('link', { name: 'Scenario Studio' }).click();
    await page.getByRole('button', { name: 'Add rule' }).click();
    const handles = page.locator('.rule-card [aria-label^="Drag rule"]');
    await handles.nth(1).scrollIntoViewIfNeeded();
    const uid = await page.locator('.rule-card').nth(1).getAttribute('data-rule-id');
    const start = await handles.nth(1).boundingBox();
    const destination = await handles.nth(0).boundingBox();
    await page.mouse.move(start.x + start.width / 2, start.y + start.height / 2);
    await page.mouse.down();
    await page.mouse.move(start.x + start.width / 2, destination.y + destination.height / 2, {
      steps: 24,
    });
    await page.mouse.up();
    await poll(async () => (await saved())?.rules?.[0]?.uid === uid);

    await page.getByRole('link', { name: 'Wiring Studio' }).click();
    const original = await validate(await saved());
    const used = new Set(original.connections.filter((w) => w.key).map((w) => w.gpio));
    const pin = original.connections
      .find((w) => w.key === 'hc-sr04.TRIG')
      .options.find((pin) => !used.has(pin) && awaitablePin(pin));
    function awaitablePin(pin) {
      return [13, 14, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33].includes(pin);
    }
    assert.ok(pin);
    for (const check of await page.getByRole('checkbox').all()) await check.check();
    await page.getByText('Configuration checks passed').waitFor();
    await page.getByRole('button', { name: 'Select HC-SR04 TRIG' }).click();
    await page.getByRole('button', { name: 'D' + pin, exact: true }).click();
    await poll(async () => (await saved())?.wiring?.['hc-sr04.TRIG'] === pin);
    const rewiredProject = await saved();
    const rewired = await validate(rewiredProject);
    assert.deepEqual(rewiredProject.confirmations, []);
    assert.notEqual(rewired.revisions.topology, original.revisions.topology);
    assert.equal(rewired.revisions.scenario, original.revisions.scenario);

    const module = page.locator('[data-module="hc-sr04"] .drag-handle');
    await module.scrollIntoViewIfNeeded();
    const box = await module.boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 2 + 24, box.y + box.height / 2 + 24, { steps: 16 });
    await page.mouse.up();
    await poll(async () => !!(await saved())?.layout?.modules?.['hc-sr04']);
    const layout = await validate(await saved());
    assert.equal(layout.revisions.topology, rewired.revisions.topology);
    assert.equal(layout.revisions.scenario, rewired.revisions.scenario);
    assert.notEqual(layout.revisions.layout, rewired.revisions.layout);
    assert.equal(await (await page.request.get(base + '/api/job')).json(), null);

    await page.getByRole('button', { name: 'Undo', exact: true }).click();
    await poll(async () => !(await saved())?.layout?.modules?.['hc-sr04']);
    assert.equal((await validate(await saved())).revisions.topology, rewired.revisions.topology);
    await page.getByRole('button', { name: 'Redo', exact: true }).click();
    await poll(async () => !!(await saved())?.layout?.modules?.['hc-sr04']);

    await page.reload();
    await page.locator('[data-module="hc-sr04"] .drag-handle').waitFor();
    assert.equal((await validate(await saved())).revisions.layout, layout.revisions.layout);
    assert.deepEqual(errors, []);
    console.log(
      'Browser verified commissioning without physical hardware, drag priority, GPIO reconnection, approval invalidation, layout isolation and persistence.',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
