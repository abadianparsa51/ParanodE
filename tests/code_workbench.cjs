const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');

const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8793';
const browserOptions = process.env.PAOS_BROWSER ? { executablePath: process.env.PAOS_BROWSER } : {};
const contents = 'int extensionValue() { return 17; }';

async function poll(check) {
  for (let attempt = 0; attempt < 60; attempt++) {
    const result = await check();
    if (result) return result;
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  throw new Error('Extension state did not reach the expected revision');
}

(async () => {
  const browser = await chromium.launch(browserOptions);
  try {
    const page = await browser.newPage({ viewport: { width: 1300, height: 950 } });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    const post = async (path, data) => {
      const response = await page.request.post(base + '/api/' + path, { data });
      assert.ok(response.ok(), await response.text());
      return response;
    };
    const newProject = await (await post('projects/new', { template: 'proximity-led' })).json();
    const project = await (await post('projects/save', newProject)).json();
    const draft = async () =>
      (await page.request.get(base + '/api/ide/draft/' + project.id)).json();
    const editor = (name) => page.locator('.cm-content[aria-label="' + name + '"]');
    await page.goto(base);
    await page.getByRole('link', { name: 'Expert IDE' }).click();
    await page.getByRole('heading', { name: 'Expert IDE' }).waitFor();
    await editor('src/main.cpp').waitFor();
    assert.equal(await editor('src/main.cpp').getAttribute('aria-readonly'), 'true');
    await page.getByRole('button', { name: 'platformio.ini', exact: true }).click();
    await editor('platformio.ini')
      .getByText(/platform/, { exact: false })
      .first()
      .waitFor();
    await page.getByRole('button', { name: 'Search', exact: true }).click();
    await page.locator('.cm-search input[name=search]').fill('framework');
    await page.locator('.cm-search input[name=search]').press('Escape');

    await page.getByRole('button', { name: 'New extension file' }).click();
    await page.getByRole('textbox', { name: 'File name' }).fill('extension.cpp');
    await page.getByRole('button', { name: 'Create file', exact: true }).click();
    const code = editor('user/extension.cpp');
    await code.click();
    await page.keyboard.insertText(contents);
    await page.getByRole('button', { name: 'Undo', exact: true }).click();
    assert.equal((await code.textContent()).trim(), '');
    await page.getByRole('button', { name: 'Redo', exact: true }).click();
    assert.match(await code.textContent(), /return 17/);
    const first = await poll(async () => {
      const result = await draft();
      return (
        result.files.some(
          (file) => file.path === 'user/extension.cpp' && file.content === contents,
        ) && result
      );
    });
    await page.getByRole('button', { name: 'Rename', exact: true }).click();
    await page.getByRole('textbox', { name: 'File name' }).fill('custom.cpp');
    await page.getByRole('button', { name: 'Rename file', exact: true }).click();
    await poll(async () => (await draft()).files.some((file) => file.path === 'user/custom.cpp'));
    const download = page.waitForEvent('download');
    await page.getByRole('link', { name: 'Export saved extensions' }).click();
    assert.equal(
      (await fs.readFile(await (await download).path())).subarray(0, 4).toString('hex'),
      '504b0304',
    );

    await page.reload();
    await page.getByRole('button', { name: 'user/custom.cpp' }).click();
    assert.match(await editor('user/custom.cpp').textContent(), /return 17/);
    await page.getByText('Extension revision history', { exact: true }).click();
    await page.getByRole('button', { name: 'Compare revision ' + first.revision }).click();
    await page.getByRole('button', { name: 'Load this revision' }).click();
    await page.getByRole('button', { name: 'Save extensions' }).click();
    await poll(async () =>
      (await draft()).files.some((file) => file.path === 'user/extension.cpp'),
    );

    await page.getByRole('button', { name: 'user/extension.cpp' }).click();
    const server = await draft();
    await post('ide/draft/' + project.id, {
      expected_revision: server.revision,
      files: [{ path: 'user/external.cpp', content: 'int externalValue = 3;' }],
    });
    await editor('user/extension.cpp').click();
    await page.keyboard.press('Control+End');
    await page.keyboard.insertText('\n// local edit');
    await page.getByRole('region', { name: 'Extension conflict' }).waitFor();
    assert.match(await editor('user/extension.cpp').textContent(), /local edit/);
    assert.deepEqual(
      (await draft()).files.map((file) => file.path),
      ['user/external.cpp'],
    );
    await page.getByRole('button', { name: 'Save local draft as a new revision' }).click();
    await poll(async () =>
      (await draft()).files.some((file) => file.content.includes('local edit')),
    );
    await page.getByRole('button', { name: 'Delete', exact: true }).click();
    await page.getByRole('button', { name: 'Confirm delete' }).click();
    await poll(async () => (await draft()).files.length === 0);
    await page.setViewportSize({ width: 380, height: 780 });
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
      false,
    );

    if (process.env.PAOS_IDE_BUILD === '1') {
      await page.getByRole('button', { name: 'Compile generated' }).click();
      await page
        .locator('.ide-build-log')
        .getByText(/firmware.bin|compile/, { exact: false })
        .first()
        .waitFor({ timeout: 120000 });
      await page.getByText(/complete · compile/).waitFor({ timeout: 120000 });
    }
    await page.getByRole('button', { name: 'Live Monitor', exact: true }).click();
    await page.getByRole('heading', { name: 'Live Monitor' }).waitFor();
    assert.deepEqual(errors, []);
    console.log(
      'Expert IDE verified generated source, search, editable tabs, undo/redo, autosave, rename, ZIP export, revision diff/restore, conflict resolution and delete.',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
