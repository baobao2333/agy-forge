const { chromium } = require(
  process.env.HOME + '/.local/share/codex-toolchains/web-test-env/node_modules/playwright',
);
const assert = require('node:assert/strict');
(async () => {
  const b = await chromium.launch({
    executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    headless: true,
  });
  const p = await b.newPage({ viewport: { width: 1440, height: 960 } });
  p.setDefaultTimeout(6000);
  const errors = [];
  p.on('pageerror', (e) => errors.push(e.message));
  p.on('console', (msg) => {
    if (msg.type() === 'warning') errors.push(msg.text());
  });
  const click = async (s) => p.locator(s).first().click(),
    fill = async (name, value) => p.locator('#pop [name=' + name + ']').fill(value);
  const snapshot = async () => await p.evaluate(() => fetch('/api/board').then((r) => r.json()));
  await p.goto('http://127.0.0.1:43822/');
  await p.waitForSelector('.card');
  const title = '工单验证 ' + Date.now().toString().slice(-6);
  await click('#add');
  assert.equal(await p.locator('#pop input,#pop textarea,#pop select').count(), 1);
  await p.keyboard.press('Escape');
  const seed = await p.evaluate(
    async (title) =>
      fetch('/api/action', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Factory-Request': 'local' },
        body: JSON.stringify({
          action: 'new',
          title,
          ask: '只读检查，不要修改文件。',
          cwd: '~/Projects/agent-factory',
          checks: [
            ['收到回复', false],
            ['确认核验凭证', false],
          ],
          pri: 0,
        }),
      }).then((r) => r.json()),
    title,
  );
  await p.reload();
  await click('[data-card="' + seed.id + '"]');
  await p.waitForSelector('#drawer[open]');
  const item = async () => (await snapshot()).tickets.find((t) => t.title === title);
  let t = await item();
  assert.equal(t.stage, 'plan');
  console.log('ticket', t.id);
  assert.equal(await p.locator('#drawer .checkproof').count(), 2);
  assert.equal(await p.locator('#drawer [data-check]').count(), 0);
  await click('#drawer [data-act=attach]');
  await click('.choice');
  await click('#pop button.primary');
  await p.waitForSelector('#drawer button[data-act=detach]');
  assert.ok((await item()).sessions.length > 0);
  await click('#drawer button[data-act=detach]');
  await p.waitForFunction(() => !document.querySelector('#drawer button[data-act=detach]'));
  assert.equal((await item()).sessions.length, 0);
  console.log('new, checks, attach/detach OK');
  await p.keyboard.press('Escape');
  const card = p.locator('[data-card="' + t.id + '"]');
  const drop = async (s, q) => {
    // A card can already be in the destination cell while its 410 ms move is in flight.
    await card.evaluate(async node => Promise.allSettled(node.getAnimations().map(a => a.finished)));
    const dest = p.locator('.cell[data-stage=' + s + '][data-pri="' + q + '"]');
    await card.dragTo(dest, { targetPosition: { x: 15, y: 18 } });
  };
  await drop('decide', 0);
  await p.selectOption('#pop [name=risk]', '设计');
  await fill('decision', '验证能否按工单归集');
  await click('#pop .primary');
  await p.waitForSelector('.decide [data-card="' + t.id + '"]');
  await drop('plan', 1);
  await p.waitForSelector('.plan[data-pri="1"] [data-card="' + t.id + '"]');
  assert.equal((await item()).pri, 1);
  console.log('drag stage/priority and decision OK');
  await click('[data-page=processes]');
  await p.waitForSelector('tbody tr');
  await click('[data-page=review]');
  await p.waitForSelector('#digest');
  await click('[data-page=rules]');
  await p.fill('#rulesForm [name=context]', '只读验证');
  await click('#rulesForm button.primary');
  await p.waitForFunction(() => document.querySelector('#hint').innerText === '规则已保存');
  await click('[data-page=board]');
  await click('[data-act=feedback]');
  await fill('body', '测试反馈');
  await click('#pop .primary');
  await p.waitForSelector('[data-act=convert]');
  await click('[data-act=convert]');
  assert.equal(await p.locator('#pop textarea').inputValue(), '测试反馈');
  await p.keyboard.press('Escape');
  assert.deepEqual(errors, []);
  console.log('processes, review, rules, feedback OK');
  await drop('build', 1);
  await p.waitForSelector('#pop [name=task]');
  assert.equal((await item()).runs.length, 0);
  if (process.env.RUN_JOB === '1') {
    await click('#pop .primary');
    await p.waitForSelector('#drawer[open]');
    console.log('launched', JSON.stringify((await item()).runs.map((x) => [x.pid, x.state])));
    if (process.env.STOP_JOB === '1') {
      await p.keyboard.press('Escape');
      await drop('plan', 1);
      await click('#pop button.danger');
      await p.waitForFunction(
        async (id) =>
          (await fetch('/api/board').then((r) => r.json())).tickets.find((t) => t.id === id).runs[0].state ===
          'stopped',
        t.id,
        { timeout: 12000 },
      );
      console.log('stopped OK');
    }
  } else {
    await p.keyboard.press('Escape');
    console.log('cancel start OK');
  }
  await b.close();
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
