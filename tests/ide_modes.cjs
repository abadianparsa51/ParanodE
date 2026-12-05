const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8830';
async function until(check, timeout = 30000) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    const value = await check();
    if (value) return value;
    await new Promise((r) => setTimeout(r, 150));
  }
  throw new Error('State did not reach the required value');
}
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    const project = await (
      await page.request.post(base + '/api/projects/new', { data: { template: 'proximity-led' } })
    ).json();
    const saved = await (
      await page.request.post(base + '/api/projects/save', { data: project })
    ).json();
    const draft = async () =>
      await (await page.request.get(base + '/api/ide/draft/' + saved.id)).json();
    const compile = async () => {
      const [response] = await Promise.all([
        page.waitForResponse(
          (r) => r.url() === base + '/api/job' && r.request().method() === 'POST',
        ),
        page.getByRole('button', { name: 'Compile saved source', exact: true }).click(),
      ]);
      assert.ok(response.ok(), await response.text());
      const initial = await response.json();
      return until(async () => {
        const job = await (await page.request.get(base + '/api/job')).json();
        return job.id === initial.id && job.state !== 'running' && job;
      }, 150000);
    };
    await page.goto(base + '/#ide');
    await page.getByLabel('Source mode', { exact: true }).selectOption('hybrid');
    await page.getByRole('button', { name: 'Add mode scaffold' }).click();
    await until(async () => {
      const d = await draft();
      return d.files.some((f) => f.path === 'user/hooks.cpp') && d;
    });
    const good = (await draft()).files.find((f) => f.path === 'user/hooks.cpp').content;
    const hybrid = await compile();
    assert.equal(hybrid.state, 'complete', hybrid.log.join('\n'));
    assert.equal(hybrid.source_mode, 'hybrid');
    const editor = page.locator('.cm-content[aria-label="user/hooks.cpp"]');
    await editor.fill('void paosUserLoop(){ this is invalid C++; }');
    await until(async () => {
      const d = await draft();
      return d.files.some((f) => f.content.includes('this is invalid')) && d;
    });
    const failed = await compile();
    assert.equal(failed.state, 'failed');
    assert.ok(failed.diagnostics.some((d) => d.severity === 'error'));
    const diagnostic = page
      .getByRole('button')
      .filter({ hasText: /src\/user\/hooks.cpp:\d+ error:/ })
      .first();
    await diagnostic.click();
    assert.equal(await editor.getAttribute('aria-readonly'), 'false');
    await editor.fill(good);
    await until(async () => {
      const d = await draft();
      return d.files.some((f) => f.path === 'user/hooks.cpp' && f.content === good) && d;
    });
    await page.getByLabel('Library owner/name', { exact: true }).fill('bblanchon/ArduinoJson');
    await page.getByLabel('Exact library version', { exact: true }).fill('6.21.5');
    await page.getByRole('button', { name: 'Save library dependency' }).click();
    await until(async () => {
      const d = await draft();
      return (
        d.files.some((f) => f.path === 'user/dependencies.json' && f.content.includes('6.21.5')) &&
        d
      );
    });
    const libraries = await compile();
    assert.equal(libraries.state, 'complete', libraries.log.join('\n'));
    assert.equal(await page.getByRole('button', { name: 'Flash saved source' }).isDisabled(), true);
    assert.equal(
      await page.getByRole('button', { name: 'Reset source runtime' }).isDisabled(),
      true,
    );
    await page.getByLabel('Source mode', { exact: true }).selectOption('expert');
    await page.getByRole('button', { name: 'Add mode scaffold' }).click();
    await until(async () => {
      const d = await draft();
      return d.files.some((f) => f.path === 'user/main.cpp') && d;
    });
    const expert = await compile();
    assert.equal(expert.state, 'complete', expert.log.join('\n'));
    assert.equal(expert.source_mode, 'expert');
    assert.notEqual(expert.source_identity, libraries.source_identity);
    await page.reload();
    await until(
      async () => (await page.getByLabel('Source mode', { exact: true }).inputValue()) === 'expert',
    );
    await page.getByRole('button', { name: 'user/main.cpp', exact: true }).waitFor();
    assert.deepEqual(errors, []);
    console.log(
      'IDE modes: real Hybrid/Expert builds, saved revisions, clickable GCC diagnostics, pinned library UI, identity separation, mode persistence and disconnected flash/reset guards passed',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
