const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL;
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  try {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1200 } });
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    const fixture = await (
      await page.request.post(base + '/api/projects/new', { data: { template: 'proximity-led' } })
    ).json();
    const saved = await (
      await page.request.post(base + '/api/projects/save', { data: fixture })
    ).json();
    await page.goto(base + '/#scenario');
    const rule = page.locator('.rule-card').first();
    await rule.getByText('Events, state and scheduling', { exact: true }).click();
    await rule.getByRole('button', { name: 'Add variable', exact: true }).click();
    await rule.getByLabel('Register identity', { exact: true }).fill('counter');
    await rule.getByLabel('Initial number', { exact: true }).fill('1');
    await rule.getByLabel('Maximum', { exact: true }).fill('5');
    await rule.getByRole('button', { name: 'Add assignment', exact: true }).click();
    await rule
      .getByRole('group', { name: 'Assigned value', exact: true })
      .getByLabel('Number value', { exact: true })
      .fill('2');
    await rule.getByText('Action 1 expression', { exact: true }).click();
    await rule.getByRole('button', { name: 'Use typed expression', exact: true }).first().click();
    const value = rule.getByRole('group', { name: 'Actuator value', exact: true });
    await value.getByRole('combobox').first().selectOption('variable');
    let projection;
    for (let i = 0; i < 100; i++) {
      projection = (await (await page.request.get(base + '/api/projects')).json()).find(
        (p) => p.id === saved.id,
      );
      if (
        projection?.rules[0]?.composer?.runtime?.effects?.[0]?.value?.value === 2 &&
        projection.rules[0].composer.actions[0].expression?.id === 'counter'
      )
        break;
      await page.waitForTimeout(100);
    }
    assert.equal(projection.rules[0].composer.runtime.variables[0].id, 'counter');
    assert.equal(projection.rules[0].composer.actions[0].expression.id, 'counter');
    const core = await (
      await page.request.get(base + '/api/engineering/projects/' + saved.id)
    ).json();
    const response = await page.request.post(
      base + '/api/engineering/projects/' + saved.id + '/simulate',
      {
        data: {
          expected_revision: core.revision,
          arguments: { duration: 600, inputs: [{ at: 0, sensor: 'hc-sr04', value: 20 }] },
        },
      },
    );
    assert.equal(response.status(), 200, await response.text());
    const result = await response.json();
    assert.equal(result.evidence.ir.schema, 3);
    assert.ok(result.evidence.trace.some((row) => row.registers?.['1']?.counter === 2));
    await page.reload();
    await rule.getByText('Events, state and scheduling', { exact: true }).click();
    assert.equal(
      await rule.getByLabel('Register identity', { exact: true }).inputValue(),
      'counter',
    );
    assert.deepEqual(errors, []);
    console.log(
      'V3 UI: actual variable/assignment/expression edits, canonical persistence, revision-bound simulation and reload PASS',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
