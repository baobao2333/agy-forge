const { chromium } = require(
  process.env.HOME + '/.local/share/codex-toolchains/web-test-env/node_modules/playwright',
);
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({
    executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
  page.on('pageerror', (e) => console.log(e.message));
  await page.goto('http://127.0.0.1:43822/');
  await page.waitForSelector('.grid');
  await page.locator('#add').click();
  assert.equal(await page.locator('#pop input,#pop textarea,#pop select').count(), 1);
  await page.waitForTimeout(330);
  await page.screenshot({ path: '/tmp/af-intake.png' });
  await page
    .locator('#pop textarea')
    .fill('软件工厂看板收尾确认的回归测试，检查待我确认和已完成之间的移动动效。');
  const response = page.waitForResponse((r) => r.url().endsWith('/api/action'));
  await page.locator('#pop button[value=secondary]').click();
  const out = await (await response).json();
  console.log('intake result', out);
  assert.ok(out.id);
  await page.waitForSelector('[data-card="' + out.id + '"]');
  for (let i = 0; i < 90; i++) {
    const snap = await page.evaluate(
      async (id) => (await fetch('/api/board').then((r) => r.json())).tickets.find((t) => t.id === id),
      out.id,
    );
    if (!snap.running) break;
    await page.waitForTimeout(1200);
  }
  const t = await page.evaluate(
    async (id) => (await fetch('/api/board').then((r) => r.json())).tickets.find((t) => t.id === id),
    out.id,
  );
  console.log('result', t.project, t.title, t.stage, t.checks.length, t.runs[0]?.state, t.needsProject);
  assert.equal(t.cwd, '~/Projects/agent-factory');
  assert.ok(t.checks.length > 0);
  assert.equal(t.stage, 'plan');
  await browser.close();
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
