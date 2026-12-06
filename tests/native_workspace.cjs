const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8834';
async function waitFor(check) {
  for (let i = 0; i < 100; i++) {
    if (await check()) return;
    await new Promise((r) => setTimeout(r, 100));
  }
  throw Error('Canonical Workspace state not reached');
}
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  try {
    const token = process.env.PAOS_GATEWAY_TOKEN;
    const page = await browser.newPage({
      viewport: { width: 1440, height: 1200 },
      httpCredentials: token ? { username: 'operator', password: token } : undefined,
    });
    const streamed = [];
    page.on('websocket', (socket) => {
      if (socket.url().includes('/event-stream?')) {
        socket.on('framereceived', ({ payload }) => streamed.push(JSON.parse(payload)));
      }
    });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    const project = await (
      await page.request.post(base + '/api/projects/new', { data: {} })
    ).json();
    project.name = 'Native Workspace acceptance';
    const saved = await (
      await page.request.post(base + '/api/projects/save', { data: project })
    ).json();
    const core = async () =>
      await (await page.request.get(base + '/api/engineering/projects/' + saved.id)).json();
    await page.goto(base + '/#workspace');
    const workspace = page.getByRole('region', { name: 'ParanodE native Workspace' });
    await workspace.waitFor();
    await workspace.getByRole('heading', { name: 'Circuit Studio', exact: true }).waitFor();
    const hash = (await core()).semantic_hash;
    await workspace
      .getByRole('navigation', { name: 'Studio launcher' })
      .getByRole('button', { name: 'Project model', exact: true })
      .click();
    await workspace.getByRole('heading', { name: 'Shared project model' }).waitFor();
    await waitFor(async () => !(await core()).workspace.nativeWindows.project.closed);
    assert.equal((await core()).semantic_hash, hash);
    await workspace.getByLabel('Project name', { exact: true }).fill('Renamed through native PEE');
    await workspace.getByRole('button', { name: 'Rename project', exact: true }).click();
    await waitFor(async () => (await core()).model.metadata.name === 'Renamed through native PEE');
    const inspector = workspace.getByRole('region', { name: 'Project model window' });
    await inspector.getByRole('button', { name: 'Minimize window', exact: true }).click();
    await waitFor(async () => (await core()).workspace.nativeWindows.project.minimized);
    await page.reload();
    await workspace.waitFor();
    assert.equal(await inspector.isVisible(), false);
    await workspace
      .locator('footer')
      .getByRole('button', { name: 'Project model', exact: true })
      .click();
    await inspector.waitFor();
    const before = (await core()).semantic_hash;
    await inspector.getByRole('button', { name: 'Maximize window', exact: true }).click();
    await waitFor(async () => (await core()).workspace.nativeWindows.project.maximized);
    assert.equal((await core()).semantic_hash, before);
    await inspector.getByRole('button', { name: 'Close window', exact: true }).click();
    await waitFor(async () => (await core()).workspace.nativeWindows.project.closed);

    // Actual semantic operation from the embedded Circuit Studio.
    await workspace.getByLabel('Component identity', { exact: true }).fill('workspace-resistor');
    await workspace.getByLabel('Ideal model', { exact: true }).selectOption('ideal-resistor');
    await workspace.getByLabel('Model value', { exact: true }).fill('2200');
    await workspace.getByRole('button', { name: 'Add circuit component', exact: true }).click();
    await waitFor(async () =>
      (await core()).model.hardware.components.some((p) => p.id === 'workspace-resistor'),
    );
    await workspace
      .getByRole('button', { name: 'Remove workspace-resistor', exact: true })
      .waitFor();
    const draft = workspace.getByLabel('workspace-resistor resistance', { exact: true });
    await draft.fill('3300');
    await workspace
      .getByRole('region', { name: 'Circuit Studio window' })
      .getByRole('button', { name: 'Close window', exact: true })
      .click();
    await workspace
      .getByText('Apply Circuit Studio parameter edits before closing.', { exact: true })
      .waitFor();
    assert.equal((await core()).workspace.nativeWindows.circuit.closed, false);
    assert.equal(await draft.inputValue(), '3300');
    await workspace
      .getByRole('button', { name: 'Apply workspace-resistor values', exact: true })
      .click();
    await waitFor(
      async () =>
        (await core()).model.hardware.components.find((p) => p.id === 'workspace-resistor')
          .parameters.resistance === 3300,
    );

    const circuit = workspace.getByRole('region', { name: 'Circuit Studio window' });
    const title = circuit.locator('.titlebar');
    const box = await title.boundingBox();
    const old = (await core()).workspace.nativeWindows.circuit;
    await page.mouse.move(box.x + 70, box.y + 12);
    await page.mouse.down();
    await page.mouse.move(box.x + 120, box.y + 42, { steps: 10 });
    await page.mouse.up();
    await waitFor(async () => (await core()).workspace.nativeWindows.circuit.x > old.x);
    // External Workspace updates synchronize without changing semantic inputs.
    let current = await core();
    const semantic = current.semantic_hash;
    const response = await page.request.post(
      base + '/api/engineering/projects/' + saved.id + '/commands',
      {
        data: {
          expected_revision: current.revision,
          command: 'SetWorkspace',
          arguments: {
            workspace: {
              ...current.workspace,
              nativeWindows: {
                ...current.workspace.nativeWindows,
                circuit: { ...current.workspace.nativeWindows.circuit, minimized: true },
              },
            },
          },
        },
      },
    );
    assert.equal(response.status(), 200);
    await circuit.waitFor({ state: 'hidden' });
    assert.equal((await core()).semantic_hash, semantic);
    await workspace
      .locator('footer')
      .getByRole('button', { name: 'Circuit Studio', exact: true })
      .click();
    await circuit.waitFor();
    await page.goto(base + '/#boards');
    const tools = workspace.getByRole('region', { name: 'Engineering tools window' });
    await tools.waitFor();
    await tools.getByRole('heading', { name: 'Available boards', exact: true }).waitFor();
    const localName = tools.getByLabel('Project name', { exact: true });
    await localName.fill('Unsaved local draft');
    current = await core();
    const rename = await page.request.post(
      base + '/api/engineering/projects/' + saved.id + '/commands',
      {
        data: {
          expected_revision: current.revision,
          command: 'RenameProject',
          arguments: { name: 'Saved from another workspace' },
        },
      },
    );
    assert.equal(rename.status(), 200);
    await page.getByText(/Engineering changes are saved/).waitFor();
    if (token) {
      await waitFor(async () =>
        streamed.some((batch) => batch.project_id === saved.id && batch.revision === current.revision + 1),
      );
    }
    const rejected = page.waitForResponse(
      (reply) => reply.url().endsWith('/api/projects/save') && reply.status() === 409,
    );
    await tools.getByRole('button', { name: 'Save project', exact: true }).click();
    await rejected;
    assert.equal(await localName.inputValue(), 'Unsaved local draft');
    assert.equal((await core()).model.metadata.name, 'Saved from another workspace');
    await page.reload();
    await tools.getByRole('heading', { name: 'Available boards', exact: true }).waitFor();
    assert.equal(await localName.inputValue(), 'Saved from another workspace');
    await tools.getByRole('button', { name: 'Scan ports', exact: true }).click();
    await page.goto(base + '/#scenario');
    await tools.getByRole('heading', { name: 'Scenario Studio', exact: true }).waitFor();
    await page.goto(base + '/#deploy');
    await tools.getByRole('heading', { name: 'Deploy Center', exact: true }).waitFor();
    await page.screenshot({ path: `${process.env.PAOS_BROWSER_EVIDENCE || '.work'}/native-workspace-desktop.png`, fullPage: true });
    // Window lifecycle remains valid on narrow displays.
    await page.setViewportSize({ width: 390, height: 844 });
    assert.ok(await tools.isVisible());
    assert.ok(await tools.evaluate((el) => el.getBoundingClientRect().width <= 390));
    await page.screenshot({ path: `${process.env.PAOS_BROWSER_EVIDENCE || '.work'}/native-workspace-mobile.png`, fullPage: true });
    assert.equal(await page.locator('iframe').count(), 0);
    assert.deepEqual(errors, []);
    console.log(
      'Native Workspace: real circuit add/edit, pending-edit close guard, PEE rename, drag, external layout synchronization, stale draft rejection, lifecycle/reload persistence, existing board/scenario/deploy controls and mobile layout passed',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
