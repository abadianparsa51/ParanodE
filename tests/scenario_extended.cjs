const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL;
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  let page;
  try {
    page = await browser.newPage({ viewport: { width: 1600, height: 1200 } });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    const response = await page.request.post(base + '/api/projects/new', {
      data: { template: 'proximity-led' },
    });
    assert.ok(response.ok());
    const fixture = await response.json();
    const saved = await page.request.post(base + '/api/projects/save', { data: fixture });
    assert.ok(saved.ok(), await saved.text());
    await page.goto(base + '/#scenario');
    const where = page.locator('.rule-card').first().locator('.where-zone');
    await where.locator('.wrap-condition select').first().selectOption('xor');
    await where.getByRole('button', { name: 'Add condition', exact: true }).click();
    await where.getByLabel('Comparison').nth(0).selectOption('gte');
    await where.getByLabel('Comparison').nth(1).selectOption('lt');
    let project;
    for (let i = 0; i < 80; i++) {
      project = (await (await page.request.get(base + '/api/projects')).json())[0];
      const node = project?.rules[0]?.composer?.where;
      if (node?.kind === 'xor' && node.children.length === 2 && node.children[0].op === 'gte')
        break;
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    assert.equal(project.rules[0].composer.where.kind, 'xor');
    assert.equal(project.rules[0].composer.where.children.length, 2);
    const result = await page.request.post(base + '/api/simulate', {
      data: {
        project,
        duration: 1000,
        inputs: [{ at: 0, sensor: 'hc-sr04', value: 20 }],
      },
    });
    assert.ok(result.ok(), await result.text());
    const simulation = await result.json();
    assert.equal(simulation.ir.schema, 2);
    assert.equal(simulation.ir.rules[0].expression.length, 8);
    const target = simulation.ir.rules[0].actions[0].actuator;
    assert.ok(simulation.trace.some((row) => row.outputs[target] === 1));
    await page.reload();
    await where.locator('.block-toolbar > strong').filter({ hasText: /^XOR$/ }).waitFor();
    await page.screenshot({ path: '.work/scenario-xor-ui.png', fullPage: true });
    assert.deepEqual(errors, []);
    console.log('Scenario XOR: real UI edit, canonical save, HTTP simulation and reload PASS');
  } catch (error) {
    if (page) {
      await page.screenshot({ path: '.work/scenario-xor-ui-failure.png', fullPage: true });
      console.error((await page.locator('body').innerText()).slice(-9000));
    }
    throw error;
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
