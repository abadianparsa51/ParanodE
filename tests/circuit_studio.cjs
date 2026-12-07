const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8834';
async function waitFor(check) {
  for (let i = 0; i < 100; i++) {
    const value = await check();
    if (value) return value;
    await new Promise((r) => setTimeout(r, 100));
  }
  throw new Error('Expected canonical state was not reached');
}
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('console', (message) => {
      if (message.type() === 'error' && message.text().startsWith('ERROR ')) errors.push(message.text());
    });
    const project = await (
      await page.request.post(base + '/api/projects/new', { data: {} })
    ).json();
    project.name = 'Circuit acceptance';
    const saved = await (
      await page.request.post(base + '/api/projects/save', { data: project })
    ).json();
    const core = async () =>
      await (await page.request.get(base + '/api/engineering/projects/' + saved.id)).json();
    await page.goto(base + '/#circuit');
    await page.getByRole('heading', { name: 'Circuit Studio', exact: true, level: 2 }).waitFor();
    const add = async (id, profile, value) => {
      await page.getByLabel('Component identity', { exact: true }).fill(id);
      await page.getByLabel('Ideal model', { exact: true }).selectOption(profile);
      await page.getByLabel('Model value', { exact: true }).fill(String(value));
      await page.getByRole('button', { name: 'Add circuit component', exact: true }).click();
      await waitFor(async () => {
        const s = await core();
        return s.model.hardware.components.some((c) => c.id === id);
      });
      await page.getByRole('button', { name: 'Remove ' + id, exact: true }).waitFor();
    };
    await add('supply', 'ideal-dc-source', 5);
    await add('r1', 'ideal-resistor', 1000);
    await add('r2', 'ideal-resistor', 1000);
    const end = (component, pin) => JSON.stringify({ component, pin });
    const wire = async (first, second, name) => {
      await page.getByLabel('First terminal', { exact: true }).selectOption(first);
      await page.getByLabel('Second terminal', { exact: true }).selectOption(second);
      await page.getByLabel('Net label', { exact: true }).fill(name);
      await page.getByRole('button', { name: 'Connect terminals', exact: true }).click();
      await waitFor(async () => {
        const s = await core();
        return s.model.circuit.nets.some((n) => n.name === name);
      });
    };
    await wire(end('supply', 'positive'), end('r1', '1'), 'VIN');
    await wire(end('r1', '2'), end('r2', '1'), 'MID');
    await wire(end('supply', 'negative'), end('r2', '2'), 'GND');
    await page
      .getByLabel('Reference terminal', { exact: true })
      .selectOption(end('supply', 'negative'));
    await page.getByRole('button', { name: 'Run ngspice analysis', exact: true }).click();
    const evidence = page.getByRole('region', { name: 'Electrical result', exact: true });
    await page.getByText('Result · electrical-simulation', { exact: true }).waitFor();
    await page.getByText(/Operating Point · 1 samples · ngspice/).waitFor();
    await page.getByText(/Current engineering inputs/).waitFor();
    const snapshot = await core(),
      analysisRevision = snapshot.revision;
    assert.equal(await page.getByRole('img', { name: 'Computed electrical waveform' }).count(), 1);
    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export electrical result', exact: true }).click();
    const path = await (await download).path();
    const fs = require('node:fs/promises');
    const result = JSON.parse(await fs.readFile(path, 'utf8'));
    assert.equal(result.revision, analysisRevision);
    assert.equal(result.evidence.scope, 'electrical-simulation');
    const node = Object.entries(result.evidence.nodes).find(([, ends]) =>
      ends.some((e) => e.component === 'r1' && e.pin === '2'),
    )[0];
    assert.equal(
      result.evidence.result.vectors.find((v) => v.name === 'v(' + node + ')').values[0],
      2.5,
    );
    const semanticBeforeMove = (await core()).semantic_hash;
    const card = page.locator('g[aria-label="Move r1"]');
    await card.scrollIntoViewIfNeeded();
    const box = await card.boundingBox();
    await page.mouse.move(box.x + 20, box.y + 20);
    await page.mouse.down();
    await page.mouse.move(box.x + 80, box.y + 40, { steps: 10 });
    await page.mouse.up();
    const moved = await waitFor(async () => {
      const s = await core();
      return s.workspace.circuitPositions?.r1 && s;
    });
    assert.equal(moved.semantic_hash, semanticBeforeMove);
    assert.equal(await page.getByText(/STALE: engineering inputs changed/).count(), 0);
    await page.getByLabel('r2 resistance', { exact: true }).fill('2000');
    await page.getByRole('button', { name: 'Apply r2 values', exact: true }).click();
    await page.getByText(/STALE: engineering inputs changed/).waitFor();
    await page.getByRole('button', { name: 'Run ngspice analysis', exact: true }).click();
    await page.getByText(/Current engineering inputs/).waitFor();
    await page.reload();
    await page.getByRole('heading', { name: 'Circuit Studio', exact: true, level: 2 }).waitFor();
    assert.equal(await page.getByLabel('r2 resistance', { exact: true }).inputValue(), '2000');
    assert.equal((await core()).model.circuit.nets.length, 3);
    let current = await core();
    await page.request.post(base + '/api/engineering/projects/' + saved.id + '/commands', {
      data: {
        expected_revision: current.revision,
        command: 'SetCircuitComponentParameters',
        arguments: { id: 'r2', parameters: { resistance: 3000 } },
      },
    });
    await waitFor(
      async () => (await page.getByLabel('r2 resistance', { exact: true }).inputValue()) === '3000',
    );
    await page.getByLabel('r2 resistance', { exact: true }).fill('4000');
    current = await core();
    await page.request.post(base + '/api/engineering/projects/' + saved.id + '/commands', {
      data: {
        expected_revision: current.revision,
        command: 'SetCircuitComponentParameters',
        arguments: { id: 'r2', parameters: { resistance: 5000 } },
      },
    });
    await page.getByRole('alert').filter({ hasText: 'Parameter edits are preserved' }).waitFor();
    assert.equal(await page.getByLabel('r2 resistance', { exact: true }).inputValue(), '4000');
    assert.equal(
      await page.getByRole('button', { name: 'Apply r2 values', exact: true }).isDisabled(),
      true,
    );
    await page.getByRole('button', { name: 'Reload circuit', exact: true }).click();
    await waitFor(
      async () => (await page.getByLabel('r2 resistance', { exact: true }).inputValue()) === '5000',
    );
    await page.setViewportSize({ width: 380, height: 780 });
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
      false,
    );
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.goto(base + '/#simulation');
    await page.reload();
    const tools = page.getByRole('region', { name: 'Simulation Studio window' });
    await tools.getByRole('heading', { name: 'Electrical analysis', exact: true }).waitFor();
    await tools.getByLabel('Reference terminal', { exact: true }).selectOption(end('supply', 'negative'));
    await tools.getByRole('button', { name: 'Run ngspice analysis', exact: true }).click();
    await tools.getByText('Result · electrical-simulation', { exact: true }).waitFor();
    assert.equal(await tools.getByRole('img', { name: 'Computed electrical waveform' }).count(), 1);
    if (process.env.PAOS_BROWSER_EVIDENCE) {
      await page.screenshot({ path: process.env.PAOS_BROWSER_EVIDENCE + '/simulation-studio.png' });
    }
    assert.deepEqual(errors, []);
    console.log(
      'Circuit Studio: real component/net commands, ngspice result/provenance/export, parameter invalidation, persistence, Simulation Studio and mobile layout passed',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
