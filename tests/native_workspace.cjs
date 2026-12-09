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
    assert.equal(await page.locator('app-root > pa-native-workspace').count(), 1);
    assert.equal(await page.locator('.sidebar, .breadcrumbs, .workspace > .content').count(), 0);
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
    await workspace
      .getByRole('region', { name: 'Project model window' })
      .getByRole('button', { name: 'Rename project', exact: true })
      .click();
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

    const launcher = workspace.getByRole('button', { name: /Launcher/ });
    await launcher.focus();
    await page.keyboard.press('Control+k');
    const search = workspace.getByRole('searchbox', { name: 'Search applications' });
    await waitFor(() => search.evaluate((el) => el === document.activeElement));
    await search.fill('project model');
    await page.keyboard.press('Escape');
    assert.equal(await launcher.evaluate((el) => el === document.activeElement), true);
    await page.keyboard.press('Control+k');
    await search.fill('project model');
    await page.keyboard.press('Enter');
    await waitFor(() =>
      inspector.locator('[data-window-title]').evaluate((el) => el === document.activeElement),
    );
    await page.keyboard.press('Alt+Shift+PageUp');
    const circuitTitle = workspace.locator('[data-window-title="circuit"]');
    await waitFor(() => circuitTitle.evaluate((el) => el === document.activeElement));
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
    const corner = await circuit.locator('.resize-handle').boundingBox();
    assert.ok(corner);
    await page.mouse.move(corner.x + 7, corner.y + 7);
    await page.mouse.down();
    await page.mouse.move(corner.x - 75, corner.y - 44, { steps: 10 });
    await page.mouse.up();
    await waitFor(async () => (await core()).workspace.nativeWindows.circuit.width > 0);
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
    await workspace.getByRole('button', { name: 'Board Manager', exact: true }).click();
    const tools = workspace.getByRole('region', { name: 'Board Manager window' });
    await circuit.waitFor();
    await waitFor(async () => (await core()).workspace.nativeWindows.boards?.closed === false);
    await workspace.getByLabel('Window management').selectOption('tile');
    await waitFor(async () => !!(await core()).workspace.nativeWindows.boards?.tile);
    assert.equal(await workspace.locator('.studio-window.tiled:visible').count(), 2);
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
        streamed.some(
          (batch) => batch.project_id === saved.id && batch.revision === current.revision + 1,
        ),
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
    await tools.getByRole('button', { name: 'Save project', exact: true }).click();
    await page.getByRole('status').filter({ hasText: 'Project saved' }).waitFor();
    const notices = workspace.getByRole('button', { name: /^Notifications/ });
    await notices.click();
    const notificationCenter = workspace.getByRole('region', {
      name: 'Notification Center',
      exact: true,
    });
    await notificationCenter.getByText('Project saved', { exact: true }).waitFor();
    await notificationCenter
      .getByRole('button', { name: 'Clear notifications', exact: true })
      .click();
    await notificationCenter
      .getByText('No notifications in this session.', { exact: true })
      .waitFor();
    await page.keyboard.press('Escape');
    assert.equal(await notices.evaluate((el) => el === document.activeElement), true);
    await page.goto(base + '/#scenario');
    await workspace
      .getByRole('region', { name: 'Scenario Studio window' })
      .getByRole('heading', { name: 'Scenario Studio', exact: true })
      .waitFor();
    await page.goto(base + '/#breadboard');
    const breadboard = workspace.getByRole('region', {
      name: 'Breadboard Studio window',
      exact: true,
    });
    await breadboard.getByRole('button', { name: 'Add breadboard' }).click();
    await breadboard.getByRole('button', { name: 'Hole a1', exact: true }).click();
    await breadboard
      .getByRole('combobox', { name: 'Component', exact: true })
      .selectOption('workspace-resistor');
    await breadboard.getByLabel('Component pin', { exact: true }).fill('1');
    await breadboard.getByRole('button', { name: 'Place pin', exact: true }).click();
    await breadboard.getByText('a1 · workspace-resistor:1', { exact: true }).waitFor();
    assert.deepEqual((await core()).model.circuit.breadboards[0].placements, [
      { hole: 'a1', terminal: { component: 'workspace-resistor', pin: '1' } },
    ]);
    await breadboard.getByRole('button', { name: 'Check circuit', exact: true }).click();
    await breadboard.getByText(/Revision \d+ · \d+ errors/).waitFor();
    if (process.env.PAOS_BROWSER_EVIDENCE) {
      await page.setViewportSize({ width: 1912, height: 956 });
      await page.screenshot({
        path: process.env.PAOS_BROWSER_EVIDENCE + '/breadboard-studio-1912x956.png',
      });
    }
    await page.goto(base + '/#guided');
    const guide = workspace.getByRole('region', { name: 'Guided Build window', exact: true });
    await guide.getByRole('button', { name: 'Check circuit and load steps' }).click();
    await guide
      .getByText('Place workspace-resistor:1 → breadboard-1:a1', { exact: true })
      .waitFor();
    if (process.env.PAOS_BROWSER_EVIDENCE) {
      await page.screenshot({
        path: process.env.PAOS_BROWSER_EVIDENCE + '/guided-build-1912x956.png',
      });
    }
    await page.goto(base + '/#deploy');
    const deploy = workspace.getByRole('region', { name: 'Deploy Center window' });
    await deploy.getByRole('heading', { name: 'Deploy Center', exact: true }).waitFor();
    await page.screenshot({
      path: `${process.env.PAOS_BROWSER_EVIDENCE || '.work'}/native-workspace-desktop.png`,
      fullPage: true,
    });
    // Window lifecycle remains valid on narrow displays.
    await page.setViewportSize({ width: 390, height: 844 });
    assert.ok(await deploy.isVisible());
    assert.ok(await deploy.evaluate((el) => el.getBoundingClientRect().width <= 390));
    await page.screenshot({
      path: `${process.env.PAOS_BROWSER_EVIDENCE || '.work'}/native-workspace-mobile.png`,
      fullPage: true,
    });
    const secondProject = await (
      await page.request.post(base + '/api/projects/new', {
        data: { template: 'smart-gps-display' },
      })
    ).json();
    const secondSaved = await (
      await page.request.post(base + '/api/projects/save', {
        data: { ...secondProject, name: 'Second workspace project' },
      })
    ).json();
    assert.ok(secondSaved.id);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(base + '/#overview');
    await page.reload();
    const projects = workspace.getByRole('region', { name: 'Project Manager window', exact: true });
    await projects.getByRole('button', { name: /Second workspace project/ }).click();
    await waitFor(() =>
      workspace
        .locator('.project-context')
        .evaluate((el) => el.textContent.includes('Second workspace project')),
    );
    await page.reload();
    await waitFor(() =>
      workspace
        .locator('.project-context')
        .evaluate((el) => el.textContent.includes('Second workspace project')),
    );
    await workspace.getByRole('region', { name: 'Board Manager window', exact: true }).waitFor();
    const rail = workspace.getByRole('navigation', { name: 'Studio launcher' });
    await rail.getByRole('button', { name: 'Module Store', exact: true }).click();
    const modules = workspace.getByRole('region', { name: 'Module Store window', exact: true });
    const sensor = modules
      .locator('article')
      .filter({ has: page.getByRole('heading', { name: 'BH1750 Light Sensor', exact: true }) });
    await sensor
      .getByRole('button', { name: 'Properties for BH1750 Light Sensor', exact: true })
      .click();
    await modules
      .getByRole('complementary', { name: 'Module properties' })
      .getByRole('heading', { name: 'BH1750 Light Sensor' })
      .waitFor();
    await sensor.getByRole('button', { name: 'Add to project', exact: true }).click();
    await modules.getByRole('button', { name: 'Save project', exact: true }).click();
    const activeProject = async () =>
      await (await page.request.get(base + '/api/engineering/projects/' + secondSaved.id)).json();
    await waitFor(async () =>
      (await activeProject()).model.hardware.components.some(
        (component) => component.profile === 'bh1750',
      ),
    );
    await rail.getByRole('button', { name: 'Wiring Studio', exact: true }).click();
    await workspace
      .getByRole('region', { name: 'Wiring Studio window', exact: true })
      .getByRole('heading', { name: 'BH1750 Light Sensor', exact: true })
      .waitFor();
    assert.equal((await activeProject()).id, secondSaved.id);
    assert.equal(await page.locator('iframe').count(), 0);
    assert.deepEqual(errors, []);
    console.log(
      'Native Workspace: real circuit add/edit, pending-edit close guard, PEE rename, drag, external layout synchronization, stale draft rejection, lifecycle/reload persistence, board/scenario/deploy controls, canonical breadboard placement and Guided Build, keyboard navigation, project restoration, module propagation and mobile layout passed',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
