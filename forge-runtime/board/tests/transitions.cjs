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
  const errors = [];
  let opened;
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (e) => {
    if (e.type() === 'warning') errors.push(e.text());
  });
  page.setDefaultTimeout(5800);
  await page.addInitScript(() => {
    const original = Element.prototype.animate;
    window.motion = [];
    Element.prototype.animate = function (frames, options) {
      if (this.dataset?.card)
        window.motion.push({ id: this.dataset.card, frames, duration: options.duration });
      return original.call(this, frames, options);
    };
  });
  await page.route('**/api/board', async (route) => {
    const response = await route.fetch(),
      d = await response.json();
    const base = d.tickets[0],
      session = Object.values(d.sessions)[0];
    d.sessions['AGY:question'] = {
      ...session,
      id: 'AGY:question',
      src: 'AGY',
      uid: 'question',
      status: 'wait',
      parent: 'root',
    };
    d.tickets.push({
      ...base,
      id: 'example-wait',
      src: 'AGY',
      stage: 'decide',
      status: 'wait',
      actionSession: 'AGY:question',
      requests: [{ session: 'AGY:question', text: '请在两套方案中选择一套' }],
      pri: 0,
      project: '测试',
      sessions: [session.id, 'AGY:question'],
      busy: 0,
      title: '选择交互方案',
      brief: '请在两套方案中选择一套',
      checks: [],
      proof: [],
      archived: false,
      accepted: 0,
      verification: null,
      needsProject: false,
    });
    await route.fulfill({ response, json: d });
  });
  await page.route('**/api/action', async (route) => {
    const d = route.request().postDataJSON();
    if (d.action === 'open') {
      opened = d.id;
      await route.fulfill({ json: { sent: true } });
    } else await route.continue();
  });
  await page.goto('http://127.0.0.1:43822/');
  await page.waitForSelector('.grid');
  const create = async (title, stage) =>
    page.evaluate(
      async ({ title, stage }) =>
        (
          await fetch('/api/action', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-Factory-Request': 'local' },
            body: JSON.stringify({
              action: 'new',
              title,
              ask: '已交付，等待确认',
              stage,
              pri: 0,
              project: '测试',
              checks: [],
            }),
          })
        ).json(),
      { title, stage },
    );
  const pending = await create('确认回归结果', 'confirm');
  const other = await create('检查列表样式', 'confirm');
  await page.reload();
  const sel = '[data-card="' + pending.id + '"]';
  await page.waitForSelector(sel);
  await page.waitForTimeout(360);
  const yellow = page.locator('.act-now[data-card="example-wait"]');
  assert.equal(await yellow.evaluate((n) => getComputedStyle(n).borderTopColor), 'rgb(239, 144, 22)');
  await yellow.locator('h3').click();
  await page.waitForTimeout(200);
  assert.equal(opened, 'AGY:question');
  assert.equal(await page.locator('#drawer:visible').count(), 0);
  await page.evaluate(() => {
    window.motion = [];
    window.savedGrid = document.querySelector('.grid');
  });
  await page.locator(sel).evaluate((c) => (window.savedCard = c));
  await page.locator(sel + ' .signoff').click();
  await page.waitForSelector('.complete ' + sel);
  const moved = await page.evaluate(
    (id) => ({
      count: document.querySelectorAll('[data-card="' + id + '"]').length,
      sameNode: window.savedCard === document.querySelector('[data-card="' + id + '"]'),
      sameGrid: window.savedGrid === document.querySelector('.grid'),
      motion: window.motion.filter((x) => x.id === id),
    }),
    pending.id,
  );
  assert.equal(moved.count, 1);
  assert.equal(moved.sameNode, true);
  assert.equal(moved.sameGrid, true);
  assert.ok(moved.motion.some((m) => m.duration >= 300 && m.frames[0].transform.includes('translate(')));
  console.log(
    'one-click signoff, jump to exact child, reused DOM, moved with',
    moved.motion[0].duration + ' ms',
  );
  await page.waitForTimeout(510);
  await page.screenshot({ path: '/tmp/af-final-flow.png' });
  await page.reload();
  await page.waitForSelector('.complete ' + sel);
  await page.locator(sel).click();
  await page.locator('#drawer .dfoot [data-act=reopen]').click();
  await page.waitForSelector('.confirm ' + sel);
  await page.keyboard.press('Escape');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.evaluate(() => (window.motion = []));
  await page.locator(sel + ' .signoff').click();
  await page.waitForSelector('.complete ' + sel);
  assert.equal(await page.evaluate(() => window.motion.length), 0);
  assert.deepEqual(errors, []);
  console.log('reload, reopen, reduced motion OK');
  await browser.close();
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
