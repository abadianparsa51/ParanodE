const assert = require('node:assert/strict');
const { chromium } = require(process.env.PAOS_PLAYWRIGHT || 'playwright');
const base = process.env.PAOS_TEST_URL || 'http://127.0.0.1:8830';
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.PAOS_BROWSER });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(base);
    await page.getByRole('heading', { name: 'First boot setup', exact: true }).waitFor();
    await page.getByLabel('Language', { exact: true }).selectOption('fa');
    await page.getByLabel('Experience mode', { exact: true }).selectOption('guided');
    await page.getByRole('button', { name: 'Save preferences', exact: true }).click();
    await page.getByRole('status').filter({ hasText: 'Workspace preferences saved.' }).waitFor();
    assert.equal(await page.locator('html').getAttribute('lang'), 'fa');
    assert.equal(await page.locator('html').getAttribute('dir'), 'rtl');
    assert.equal(await page.getByRole('link', { name: 'Expert IDE', exact: true }).count(), 0);
    await page.getByRole('button', { name: 'Show all tools', exact: true }).click();
    await page.getByRole('link', { name: 'Expert IDE', exact: true }).waitFor();
    assert.equal(
      await page.getByRole('button', { name: 'Reboot PA OS', exact: true }).isDisabled(),
      true,
    );
    await page.reload();
    await page.getByRole('heading', { name: 'First boot setup', exact: true }).waitFor();
    assert.equal(await page.getByLabel('Language', { exact: true }).inputValue(), 'fa');
    await page.getByRole('button', { name: 'Finish setup', exact: true }).click();
    await page.getByRole('status').filter({ hasText: 'First boot setup completed.' }).waitFor();
    await page.getByLabel('Language', { exact: true }).selectOption('en');
    await page.getByLabel('Experience mode', { exact: true }).selectOption('expert');
    await page.getByRole('button', { name: 'Save preferences', exact: true }).click();
    await page.getByRole('status').filter({ hasText: 'Workspace preferences saved.' }).waitFor();
    await page.goto(base);
    await page.getByRole('heading', { name: 'Expert IDE', exact: true }).waitFor();
    assert.equal(await page.locator('html').getAttribute('dir'), 'ltr');
    const prefs = await (await page.request.get(base + '/api/system/preferences')).json();
    assert.equal(prefs.firstBootComplete, true);
    assert.equal(prefs.experience, 'expert');
    // Labelled UI fixtures exercise controls; no Linux or power operation executes on this host.
    const fixture = {
      available: true,
      devices: [{ interface: 'wlan0', type: 'wifi', state: 'disconnected', connection: '--' }],
      connections: [
        {
          uuid: '12345678-1234-1234-1234-123456789abc',
          name: 'Wired',
          type: 'ethernet',
          interface: 'eth0',
        },
      ],
      displays: [
        {
          name: 'HDMI-A-1',
          description: 'Monitor fixture',
          enabled: true,
          scale: 1,
          transform: 'normal',
          modes: [
            { width: 1920, height: 1080, refresh: 60000, current: true, preferred: true },
            { width: 1280, height: 720, refresh: 60000, current: false, preferred: false },
          ],
        },
      ],
      pending_display: null,
    };
    const calls = [];
    await page.route('**/api/system/control', async (route) => {
      if (route.request().method() === 'GET') {
        await route.fulfill({ json: fixture });
        return;
      }
      const request = route.request().postDataJSON();
      calls.push(request);
      if (request.action === 'network-detail') {
        await route.fulfill({
          json: {
            configuration: {
              'ipv4.method': 'auto',
              'ipv4.addresses': '',
              'ipv4.gateway': '',
              'ipv4.dns': '',
            },
          },
        });
        return;
      }
      if (request.action === 'wifi-scan') {
        await route.fulfill({
          json: {
            access_points: [{ ssid: 'Home:Lab', signal: 80, security: 'WPA2', current: false }],
          },
        });
        return;
      }
      if (request.action === 'display-apply')
        fixture.pending_display = { token: 'a'.repeat(32), seconds: 30 };
      if (request.action === 'display-confirm' || request.action === 'display-revert')
        fixture.pending_display = null;
      await route.fulfill({
        json: {
          applied: true,
          ...(fixture.pending_display ? { pending_display: fixture.pending_display } : {}),
        },
      });
    });
    await page.goto(base + '/#system');
    await page.getByRole('heading', { name: 'Network settings', exact: true }).waitFor();
    await page.getByLabel('Connection', { exact: true }).selectOption(fixture.connections[0].uuid);
    await page.getByLabel('IPv4 method', { exact: true }).selectOption('manual');
    await page.getByLabel('IPv4 address and prefix', { exact: true }).fill('192.168.1.20/24');
    await page.getByLabel('IPv4 gateway', { exact: true }).fill('192.168.1.1');
    await page.getByLabel('IPv4 DNS servers', { exact: true }).fill('1.1.1.1');
    await page.getByRole('button', { name: 'Apply network settings', exact: true }).click();
    await page
      .getByRole('status')
      .filter({ hasText: 'NetworkManager confirmed connection activation.' })
      .waitFor();
    assert.ok(calls.some((r) => r.action === 'network-apply' && r.address === '192.168.1.20/24'));
    await page.getByRole('button', { name: 'Scan Wi-Fi', exact: true }).click();
    await page.getByLabel('Nearby network', { exact: true }).selectOption('Home:Lab');
    await page.getByLabel('Wi-Fi passphrase', { exact: true }).fill('fixture-password');
    await page.getByRole('button', { name: 'Connect Wi-Fi', exact: true }).click();
    await page
      .getByRole('status')
      .filter({ hasText: 'NetworkManager confirmed Wi-Fi activation.' })
      .waitFor();
    assert.equal(await page.getByLabel('Wi-Fi passphrase', { exact: true }).inputValue(), '');
    await page.getByLabel('Display mode', { exact: true }).selectOption('1280x720@60000');
    await page.getByLabel('Display scale', { exact: true }).fill('1.25');
    await page.getByLabel('Display rotation', { exact: true }).selectOption('90');
    await page.getByRole('button', { name: 'Try display settings', exact: true }).click();
    await page.getByRole('button', { name: 'Keep display settings', exact: true }).waitFor();
    await page.getByRole('button', { name: 'Keep display settings', exact: true }).click();
    await page
      .getByRole('status')
      .filter({ hasText: 'Display settings confirmed and saved.' })
      .waitFor();
    assert.ok(
      calls.some(
        (r) =>
          r.action === 'display-apply' &&
          r.configuration.width === 1280 &&
          r.configuration.transform === '90',
      ),
    );
    assert.equal(
      await page.getByRole('button', { name: 'Reboot PA OS', exact: true }).isDisabled(),
      true,
    );
    await page
      .getByLabel('Work is saved and the connected circuit can safely restart.', { exact: true })
      .check();
    await page.getByRole('button', { name: 'Reboot PA OS', exact: true }).click();
    await page.getByRole('status').filter({ hasText: 'System reboot requested.' }).waitFor();
    assert.ok(
      calls.some((r) => r.action === 'power' && r.operation === 'reboot' && r.confirmed === true),
    );
    assert.deepEqual(errors, []);
    console.log(
      'System settings: real first-boot/preferences persistence, RTL/modes and unsupported-host guards; labelled network/display/power UI fixtures passed',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
