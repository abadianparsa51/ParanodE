const assert = require('node:assert/strict');
const { readFile } = require('node:fs/promises');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');

const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8777';
const browserOptions = process.env.PAOS_BROWSER ? { executablePath: process.env.PAOS_BROWSER } : {};

async function poll(check) {
  for (let attempt = 0; attempt < 70; attempt++) {
    const result = await check();
    if (result) return result;
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  throw new Error('Timed out waiting for persisted project state');
}

(async () => {
  const browser = await chromium.launch(browserOptions);
  try {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1100 } });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    const post = async (path, data) => {
      const response = await page.request.post(base + '/api/' + path, { data });
      assert.ok(response.ok(), await response.text());
      return response;
    };
    const saved = async () => (await (await page.request.get(base + '/api/projects')).json())[0];
    const validate = async (project) => (await post('validate', project)).json();
    const fixture = await (await post('projects/new', { template: 'proximity-led' })).json();
    fixture.modules.push('jqc-3ff');
    await post('projects/save', fixture);
    await page.goto(base + '/#scenario');

    const rule = page.locator('.rule-card').first();
    const tool = (name) => page.locator('.toolbox-block').filter({ hasText: name });
    const where = rule.locator('.where-zone');
    const then = rule.locator('.then-zone');
    const release = rule.locator('.release-zone');
    await tool(/^AND$/).dragTo(where.locator('.condition-block > .block-toolbar').first());
    await where.getByRole('button', { name: 'Add condition', exact: true }).click();
    const comparisons = where.getByLabel('Comparison');
    await tool(/^At least$/).dragTo(where.locator('.condition-block > .block-toolbar').last());
    assert.deepEqual(
      await comparisons.evaluateAll((fields) => fields.map((field) => field.value)),
      ['lt', 'gte'],
    );
    const conditionHandles = where.locator('[aria-label="Drag condition"]');
    await conditionHandles.nth(2).dragTo(conditionHandles.nth(1));
    assert.deepEqual(
      await comparisons.evaluateAll((fields) => fields.map((field) => field.value)),
      ['gte', 'lt'],
    );
    await where.getByLabel('Threshold', { exact: false }).first().fill('10');

    await tool(/relay/i).dragTo(then.getByRole('heading', { name: 'THEN' }));
    await then.getByLabel('Execution').selectOption('sequence');
    await tool(/^Delay$/).dragTo(then.locator('.composer-block').last().locator('.block-toolbar'));
    await tool(/^After a fixed duration$/).dragTo(
      release.getByRole('heading', { name: 'RELEASE' }),
    );
    await release.getByLabel('Duration', { exact: true }).fill('1600');
    await tool(/^AND$/).dragTo(then.getByRole('heading', { name: 'THEN' }));
    await rule.getByRole('alert').filter({ hasText: 'Drop an installed actuator' }).waitFor();

    const composed = await poll(async () => {
      const project = await saved();
      const composer = project?.rules[0]?.composer;
      return composer?.release?.ms === 1600 && composer.actions.length === 2 && project;
    });
    const simulation = await (
      await post('simulate', {
        project: composed,
        duration: 2000,
        inputs: [{ at: 0, sensor: 'hc-sr04', value: 20 }],
      })
    ).json();
    assert.equal(simulation.ir.schema, 2);
    assert.deepEqual(
      simulation.ir.rules[0].actions.map((step) => step.start_ms),
      [0, 1000],
    );
    assert.equal(simulation.ir.rules[0].release, 'duration');
    assert.equal(simulation.trace.find((tick) => tick.at === 1200).outputs['jqc-3ff'], 1);
    assert.equal(simulation.trace.find((tick) => tick.at === 1800).outputs.led, null);
    const source = await post('source', composed);
    assert.equal((await source.body()).subarray(0, 2).toString(), 'PK');
    await page.reload();
    assert.equal(await where.getByLabel('Comparison').first().inputValue(), 'gte');
    assert.equal(await release.getByLabel('Duration', { exact: true }).inputValue(), '1600');
    assert.deepEqual((await saved()).rules[0].composer, composed.rules[0].composer);

    await page.getByRole('link', { name: 'Wiring Studio' }).click();
    const svg = page.locator('.physical-board-diagram');
    await svg.waitFor();
    assert.equal(await svg.locator('[data-header="left"]').count(), 15);
    assert.equal(await svg.locator('[data-header="right"]').count(), 15);
    assert.equal(await svg.locator('[data-pin="VIN"]').getAttribute('data-state'), 'power');
    assert.equal(await svg.locator('[data-pin="D34"]').getAttribute('data-state'), 'input-only');
    const dragWire = page.getByRole('button', { name: 'Select HC-SR04 TRIG' });
    const assignments = [];
    for (const side of ['left', 'right']) {
      const before = await validate(await saved());
      const wires = before.connections.filter((wire) => wire.key);
      const options = wires.find((wire) => wire.key === 'hc-sr04.TRIG').options;
      const labels = await svg
        .locator(`[data-header="${side}"]`)
        .evaluateAll((pins) => pins.map((pin) => pin.dataset.pin));
      const label = labels.find(
        (label) =>
          /^D\d+$/.test(label) &&
          options.includes(+label.slice(1)) &&
          !wires.some((wire) => wire.gpio === +label.slice(1)),
      );
      assert.ok(label, `Free compatible pin on ${side} header`);
      await dragWire.dragTo(svg.locator(`[data-pin="${label}"] .pin-hit`));
      const pin = Number(label.slice(1));
      await poll(async () => (await saved())?.wiring?.['hc-sr04.TRIG'] === pin);
      assignments.push(pin);
    }
    await dragWire.dragTo(svg.locator('[data-pin="D12"] .pin-hit'));
    await page.getByText(/D12 cannot accept this signal/).waitFor();
    assert.equal((await saved()).wiring['hc-sr04.TRIG'], assignments[1]);
    const rewired = await validate(await saved());
    assert.deepEqual((await saved()).confirmations, []);
    assert.notEqual(rewired.revisions.topology, (await validate(composed)).revisions.topology);
    const assignment = page.getByLabel('HC-SR04 TRIG assignment');
    await assignment.selectOption('disconnected');
    await poll(async () => (await saved())?.disconnected?.includes('hc-sr04.TRIG'));
    await page.getByText(/hc-sr04.TRIG is disconnected/).waitFor();
    await assignment.selectOption(String(assignments[1]));
    await poll(
      async () =>
        (await saved())?.wiring?.['hc-sr04.TRIG'] === assignments[1] &&
        !(await saved())?.disconnected?.includes('hc-sr04.TRIG'),
    );
    await page.getByRole('button', { name: 'Rotate board' }).click();
    await poll(async () => (await saved())?.layout?.boardRotation === 180);
    const rotated = await validate(await saved());
    assert.notEqual(rotated.revisions.layout, rewired.revisions.layout);
    assert.equal(rotated.revisions.topology, rewired.revisions.topology);
    assert.equal(rotated.revisions.scenario, rewired.revisions.scenario);
    await page.getByRole('button', { name: 'Undo', exact: true }).click();
    await poll(async () => (await saved())?.layout?.boardRotation !== 180);
    await page.getByRole('button', { name: 'Redo', exact: true }).click();
    await poll(async () => (await saved())?.layout?.boardRotation === 180);
    await page.reload();
    await svg.locator('.devkit-pcb[transform^="rotate"]').waitFor();

    const downloadEvent = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Download SVG' }).click();
    const download = await downloadEvent;
    const exported = await readFile(await download.path(), 'utf8');
    assert.equal((exported.match(/data-header="left"/g) || []).length, 15);
    assert.equal((exported.match(/data-header="right"/g) || []).length, 15);
    await page.emulateMedia({ media: 'print' });
    const printBounds = await svg.evaluate((element) => {
      const bounds = element.getBoundingClientRect();
      return [...element.querySelectorAll('.physical-pin-label')].every((pin) => {
        const label = pin.getBoundingClientRect();
        return (
          label.left >= bounds.left &&
          label.right <= bounds.right &&
          label.top >= bounds.top &&
          label.bottom <= bounds.bottom
        );
      });
    });
    assert.ok(printBounds);
    const pdf = await page.pdf({ printBackground: true, path: process.env.PAOS_TEST_PDF });
    assert.equal(pdf.subarray(0, 4).toString(), '%PDF');
    await page.emulateMedia({ media: 'screen' });
    await page.getByText('Add hardware from catalog', { exact: true }).click();
    await page
      .getByRole('button', { name: 'BH1750 Light Sensor' })
      .dragTo(svg, { targetPosition: { x: 60, y: 60 } });
    await poll(async () => {
      const project = await saved();
      return project.modules.includes('bh1750') && project.layout.modules.bh1750.side === 'left';
    });
    await svg.locator('[data-module="bh1750"]').waitFor();
    assert.equal(await (await page.request.get(base + '/api/job')).json(), null);
    assert.deepEqual(errors, []);
    console.log(
      'Chromium verified composer drags and persistence, IR and simulation, both headers, disconnect and rewire, catalog placement, rotation, undo/redo, and SVG/PDF generation.',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
