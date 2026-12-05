const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8830';
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(base + '/#gps');
    await page.getByRole('button', { name: 'Load recorded replay' }).click();
    await page.getByRole('heading', { name: 'Recorded telemetry replay' }).waitFor();
    await page.getByRole('status').filter({ hasText: 'Frame 1 / 4' }).waitFor();
    assert.equal(await page.locator('pa-gps-replay svg polyline').count(), 1);
    await page.getByLabel('Recorded frame').fill('2');
    await page.getByRole('status').filter({ hasText: 'Frame 3 / 4' }).waitFor();
    await page.getByRole('button', { name: 'Restart replay' }).click();
    await page.getByLabel('Replay speed').selectOption({ label: '100x' });
    await page.getByRole('button', { name: 'Play replay' }).click();
    await page.getByRole('status').filter({ hasText: 'Frame 4 / 4' }).waitFor();
    assert.equal(await page.locator('pa-gps-replay svg circle').count(), 0);
    await page.getByRole('button', { name: 'Restart replay' }).click();
    assert.equal(await page.locator('pa-gps-replay svg circle').count(), 1);
    const projects = await (await page.request.get(base + '/api/projects')).json();
    const replay = await (
      await page.request.post(base + '/api/gps/replay', { data: projects[0] })
    ).json();
    assert.equal(replay.frames.length, 4);
    assert.ok(replay.distance_metres > 14);
    assert.equal(replay.frames[2].movement_stopped, 1);
    assert.equal(replay.frames[3].distance, null);
    assert.deepEqual(errors, []);
    console.log(
      'GPS replay: stored HTTP records, path, seek, speed, playback, gaps and events passed',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
