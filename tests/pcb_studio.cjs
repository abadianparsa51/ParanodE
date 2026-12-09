const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL;
async function waitFor(check) {
  for (let i = 0; i < 100; i++) {
    if (await check()) return;
    await new Promise((r) => setTimeout(r, 100));
  }
  throw Error('PCB canonical state not reached');
}
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  try {
    const token = process.env.PAOS_GATEWAY_TOKEN;
    const page = await browser.newPage({
      viewport: { width: 1600, height: 1200 },
      httpCredentials: token ? { username: 'operator', password: token } : undefined,
    });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    const fresh = await (await page.request.post(base + '/api/projects/new', { data: {} })).json();
    const saved = await (
      await page.request.post(base + '/api/projects/save', { data: fresh })
    ).json();
    const path = '/api/engineering/projects/' + saved.id;
    const core = async () => await (await page.request.get(base + path)).json();
    const command = async (name, args) => {
      const current = await core();
      const response = await page.request.post(base + path + '/commands', {
        data: { expected_revision: current.revision, command: name, arguments: args },
      });
      assert.equal(response.status(), 200, await response.text());
      return response.json();
    };
    for (const id of ['r1', 'r2'])
      await command('AddCircuitComponent', {
        id,
        profile: 'ideal-resistor',
        parameters: { resistance: 1000 },
      });
    await command('ReplaceCircuit', {
      nets: [
        {
          id: 'shared',
          terminals: [
            { component: 'r1', pin: '2' },
            { component: 'r2', pin: '1' },
          ],
        },
      ],
      breadboards: [],
    });
    await page.goto(base + '/#workspace');
    const workspace = page.getByRole('region', { name: 'ParanodE native Workspace' });
    await workspace.waitFor();
    await workspace
      .getByRole('navigation', { name: 'Studio launcher' })
      .getByRole('button', { name: 'PCB Studio', exact: true })
      .click();
    const pcb = workspace.getByRole('region', { name: 'PCB Studio', exact: true });
    await pcb.waitFor();
    for (const id of ['r1', 'r2']) {
      await pcb
        .getByLabel('Footprint for ' + id, { exact: true })
        .fill('Resistor_SMD:R_0603_1608Metric');
      for (const pin of ['1', '2'])
        await pcb.getByLabel('Pad for ' + id + ':' + pin, { exact: true }).fill(pin);
    }
    await pcb.getByRole('button', { name: 'Save PCB mapping', exact: true }).click();
    await waitFor(async () => (await core()).model.pcb.placements?.length === 2);
    await pcb.getByRole('button', { name: 'Run KiCad DRC', exact: true }).click();
    await pcb.getByRole('heading', { name: 'DRC: violations', exact: true }).waitFor();
    await pcb.getByText(/Missing connection between items/).waitFor();
    const download = page.waitForEvent('download');
    await pcb.getByRole('button', { name: 'Download KiCad board', exact: true }).click();
    const artifact = await (await download).path();
    const content = await require('node:fs/promises').readFile(artifact);
    assert.ok(content.includes(Buffer.from('(kicad_pcb')));
    const hash = require('node:crypto').createHash('sha256').update(content).digest('hex');
    await pcb.getByText('SHA256 ' + hash, { exact: true }).waitFor();
    await pcb.getByRole('button', { name: 'Generate schematic and run ERC', exact: true }).click();
    await pcb.getByRole('heading', { name: /^ERC: / }).waitFor();
    const nativeSchematic = page.waitForEvent('download');
    await pcb.getByRole('button', { name: 'Download project.kicad_sch', exact: true }).click();
    const schematic = await require('node:fs/promises').readFile(
      await (await nativeSchematic).path(),
    );
    assert.ok(schematic.includes(Buffer.from('(kicad_sch')));

    if (token) {
      const editor = pcb.getByRole('region', { name: 'Native KiCad editor', exact: true });
      const prepared = page.waitForResponse(
        (response) =>
          response.url().endsWith('/native-working-copies') && response.status() === 201,
      );
      await editor.getByRole('button', { name: 'Prepare working copy', exact: true }).click();
      const copy = await (await prepared).json();
      await editor.getByRole('button', { name: 'Review working copy', exact: true }).click();
      const review = editor.getByRole('region', { name: 'Working copy review', exact: true });
      await review.getByText('project.kicad_pcb · unchanged', { exact: true }).waitFor();
      if (process.env.PAOS_DATA) {
        const path = require('node:path').join(
          process.env.PAOS_DATA,
          'native-app-sessions',
          copy.id,
          'project.kicad_sch',
        );
        await require('node:fs/promises').appendFile(path, '\n');
        await editor.getByRole('button', { name: 'Review working copy', exact: true }).click();
        await review
          .getByText('project.kicad_sch · modified · Blocks import', { exact: true })
          .waitFor();
        const rejected = page.waitForResponse(
          (response) => response.url().endsWith('/commit-documents') && response.status() === 400,
        );
        const revision = (await core()).revision;
        await editor.getByRole('button', { name: 'Commit saved board', exact: true }).click();
        await rejected;
        assert.equal((await core()).revision, revision);
      }
      await editor.getByRole('button', { name: 'Discard working copy', exact: true }).click();
      await editor.getByRole('button', { name: 'Prepare working copy', exact: true }).waitFor();
    }

    await pcb.getByLabel('X mm for r1', { exact: true }).fill('12');
    const window = workspace.getByRole('region', { name: 'PCB Studio window', exact: true });
    await window.getByRole('button', { name: 'Close window', exact: true }).click();
    await workspace
      .getByRole('alert')
      .filter({ hasText: 'Save PCB mapping edits before closing.' })
      .waitFor();
    assert.ok(await pcb.isVisible());
    await command('SetCircuitComponentParameters', { id: 'r1', parameters: { resistance: 2200 } });
    await pcb.getByRole('alert').filter({ hasText: 'PCB edits are preserved' }).waitFor();
    assert.equal(await pcb.getByLabel('X mm for r1', { exact: true }).inputValue(), '12');
    await pcb.getByRole('button', { name: 'Reload PCB mapping', exact: true }).click();
    await pcb.getByText(/Stale engineering result/).waitFor();
    assert.equal(await pcb.getByLabel('X mm for r1', { exact: true }).inputValue(), '10');
    if (process.env.PAOS_TEST_KICAD_DISPLAY === '1') {
      const editor = pcb.getByRole('region', { name: 'Native KiCad editor', exact: true });
      await editor.getByRole('button', { name: 'Open KiCad editor' }).click();
      await editor.getByText('KiCad connected', { exact: true }).waitFor({ timeout: 45000 });
      const canvas = editor.locator('canvas');
      await waitFor(() => canvas.evaluate((element) => element.width > 0 && element.height > 0));
      await page.reload();
      await editor.getByText('KiCad connected', { exact: true }).waitFor({ timeout: 45000 });
      await editor.getByRole('button', { name: 'Stop editor after saving' }).click();
      await editor.getByRole('button', { name: 'Start KiCad editor' }).waitFor();
      await editor.getByRole('button', { name: 'Discard working copy' }).click();
      await editor.getByRole('button', { name: 'Open KiCad editor' }).waitFor();
      console.log('KiCad display: noVNC framebuffer, same-copy reconnect, stop and discard PASS');
    }
    await page.setViewportSize({ width: 390, height: 844 });
    assert.ok(await pcb.evaluate((el) => el.getBoundingClientRect().width <= 390));
    assert.deepEqual(errors, []);
    console.log(
      'PCB UI: native mapping/save, real KiCad DRC, native-board download/hash, draft close/conflict guards, stale result and mobile layout PASS',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
