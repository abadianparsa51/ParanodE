const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const reference = require('../design/reference/ParanodE-UI-UX/hardware-project.json');

const base = process.env.PAOS_TEST_URL;
const token = process.env.PAOS_GATEWAY_TOKEN;
const evidence = process.env.PAOS_BROWSER_EVIDENCE;
const studios = [
  { id: 'boards', name: 'Board Manager', reference: 'board-manager.jpg' },
  { id: 'wiring', name: 'Wiring Studio', reference: 'wiring-studio.jpg' },
  { id: 'scenario', name: 'Scenario Studio', reference: 'scenario-studio.jpg' },
  { id: 'display', name: 'Display Designer', reference: 'display-designer.jpg' },
  { id: 'gps', name: 'GPS Studio', reference: 'gps-studio.jpg' },
  { id: 'modules', name: 'Module Store', reference: 'module-store.jpg' },
];
const profiles = {
  SG90: 'sg90',
  'NEO-6M': 'neo-6m',
  Relay: 'jqc-3ff',
  BH1750: 'bh1750',
  'HC-SR04': 'hc-sr04',
  LED: 'led',
};

async function json(responsePromise) {
  const response = await responsePromise;
  const body = await response.json();
  assert.ok(response.ok(), JSON.stringify(body));
  return body;
}

async function prepare(page, board) {
  const fixture = await json(
    page.request.post(base + '/api/projects/new', {
      data: { template: 'smart-gps-display' },
    }),
  );
  const mapped = reference.data.sim.modules.filter((name) => Object.hasOwn(profiles, name));
  const display = 'st7735r-adafruit-358';
  const displayDesigns = structuredClone(fixture.displayDesigns);
  const screen = displayDesigns[display].screens[0];
  screen.name = 'Field Station';
  screen.background = '#080808';
  screen.widgets = reference.data.display
    .filter((widget) => !widget.binding)
    .map((widget, index) => {
      const x = Number(/left:\s*(\d+)/.exec(widget.style)?.[1] ?? 0);
      const y = Number(/top:\s*(\d+)/.exec(widget.style)?.[1] ?? 0);
      return {
        id: 'reference-label-' + index,
        text: widget.text.replace('● ', '').replace('°', '').toUpperCase(),
        type: 'text',
        x: Math.round((x * 128) / 360),
        y: Math.min(150, Math.round((y * 160) / 240)),
        scale: 1,
        color: '#b5ff00',
      };
    });

  const saved = await json(
    page.request.post(base + '/api/projects/save', {
      data: {
        ...fixture,
        name: reference.project,
        board,
        modules: [...new Set([...mapped.map((name) => profiles[name]), display])],
        rules: [
          {
            source: 'hc-sr04',
            op: 'lt',
            threshold: reference.data.sim.threshold,
            target: 'sg90',
            value: reference.data.sim.angle,
            holdMs: 0,
          },
        ],
        displayDesigns,
      },
    }),
  );
  const validation = await json(page.request.post(base + '/api/validate', { data: saved }));
  assert.ok(
    !validation.errors.some((issue) => /Display text|display widget|screen width/i.test(issue)),
    JSON.stringify(validation.errors),
  );
  return {
    validationErrors: validation.errors,
    api: base + '/api/engineering/projects/' + saved.id,
    id: saved.id,
    board,
    modules: saved.modules,
    unsupportedReferenceModules: reference.data.sim.modules.filter(
      (name) => !Object.hasOwn(profiles, name),
    ),
    omittedReferenceDisplayBindings: reference.data.display
      .filter((widget) => widget.binding)
      .map((widget) => widget.binding),
  };
}

function windowLayout(studioId, width) {
  const docked = width === 1309;
  const background = ['scenario', 'display'].filter((id) => id !== studioId);
  return Object.fromEntries(
    [...background, studioId].map((id, index) => {
      const foreground = id === studioId;
      return [
        id,
        {
          x: !docked && foreground && studioId !== 'scenario' ? 55 : 0,
          y: !docked && foreground && studioId !== 'scenario' ? 34 : 0,
          width: !docked && foreground ? 1680 : undefined,
          height: !docked && foreground ? 718 : undefined,
          maximized: docked ? foreground : id === 'scenario',
          minimized: false,
          closed: false,
          z: index + 1,
        },
      ];
    }),
  );
}

async function capture(browser, width, height, board, referenceDirectory) {
  const page = await browser.newPage({
    viewport: { width, height },
    httpCredentials: { username: 'operator', password: token },
  });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  try {
    const fixture = await prepare(page, board);
    const before = await json(page.request.get(fixture.api));
    assert.equal(before.model.metadata.name, reference.project);
    assert.equal(before.model.hardware.board, board);
    const captures = [];

    for (const studio of studios) {
      const current = await json(page.request.get(fixture.api));
      const layout = windowLayout(studio.id, width);
      const next = await json(
        page.request.post(fixture.api + '/commands', {
          data: {
            expected_revision: current.revision,
            command: 'SetWorkspace',
            arguments: { workspace: { ...current.workspace, nativeWindows: layout } },
          },
        }),
      );
      assert.equal(next.semantic_hash, before.semantic_hash);
      await page.goto(base + '/#' + studio.id);
      await page.reload();
      const workspace = page.getByRole('region', { name: 'ParanodE native Workspace' });
      await workspace.waitFor();
      const win = workspace.getByRole('region', { name: studio.name + ' window', exact: true });
      await win.waitFor();
      if (studio.id === 'scenario') {
        await win.getByRole('button', { name: 'Node view', exact: true }).click();
      }
      if (studio.id === 'display') await win.locator('pa-display-designer svg').waitFor();
      if (studio.id === 'wiring') await win.locator('.diagram-container').waitFor();
      if (studio.id === 'boards') await win.getByRole('img', { name: /conceptual PCB/ }).waitFor();
      assert.equal(await page.locator('app-root > pa-native-workspace').count(), 1);
      assert.equal(await page.locator('.sidebar, .breadcrumbs, .workspace > .content').count(), 0);
      assert.deepEqual(await workspace.boundingBox(), { x: 0, y: 0, width, height });
      const desktop = await workspace
        .getByRole('main', { name: 'Desktop', exact: true })
        .boundingBox();
      assert.equal(desktop.y, width === 1912 ? 56 : 130);
      const toolbar = await workspace
        .getByRole('toolbar', { name: 'Workspace controls', exact: true })
        .boundingBox();
      assert.ok(toolbar.width > 0 && toolbar.height > 0);
      assert.equal(toolbar.y, width === 1912 ? 0 : 56);
      assert.ok(toolbar.y + toolbar.height <= desktop.y);
      assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark');
      assert.ok((await workspace.locator('.studio-window:visible').count()) > 1);
      const screenshot = studio.id + '-' + width + 'x' + height + '.png';
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({ path: path.join(evidence, screenshot), animations: 'disabled' });
      const referenceFile = referenceDirectory
        ? {
            boards: 'boards',
            scenario: 'scenario',
            display: 'display',
            gps: 'gps',
            modules: 'modules',
          }[studio.id]
        : null;
      captures.push({
        screenshot,
        reference: referenceDirectory
          ? referenceFile
            ? referenceDirectory + '/' + referenceFile + '-desktop.jpg'
            : null
          : studio.reference,
        geometry: await win.boundingBox(),
        revision: next.revision,
      });
    }
    assert.deepEqual(errors, []);
    return {
      viewport: { width, height },
      project: reference.project,
      board,
      modules: fixture.modules,
      semanticHash: before.semantic_hash,
      validationErrors: fixture.validationErrors,
      unmatchedData: {
        unsupportedReferenceModules: fixture.unsupportedReferenceModules,
        extraRegisteredDisplay: 'st7735r-adafruit-358',
        omittedReferenceDisplayBindings: fixture.omittedReferenceDisplayBindings,
        nativeDisplayResolution: '128 × 160',
        displayText: 'Uppercased and unsupported glyphs removed for the built-in panel font.',
        gpsTelemetry: 'No physical receiver or recorded reference route.',
        scenarioInputs:
          'Reference rule threshold and action are configured. Live simulated sensor inputs are not replayed.',
      },
      captures,
    };
  } finally {
    await page.close();
  }
}

(async () => {
  assert.ok(
    base && token && evidence,
    'Use an isolated authenticated gateway and a capture directory.',
  );
  await fs.mkdir(evidence, { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  try {
    const results = [];
    for (const args of [
      [1912, 956, 'esp32-s3-mini', ''],
      [1309, 818, 'esp32-devkit', 'engineering-workspace'],
    ]) {
      results.push(await capture(browser, ...args));
    }
    await fs.writeFile(
      path.join(evidence, 'reference-capture.json'),
      JSON.stringify(results, null, 2),
    );
    console.log(
      'Captured 12 authenticated Studio views from revision-bound Field Station fixtures.',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
