// Real HTTP and DOM, disposable ledger and isolated executor. No user sessions or backend writes.
const { chromium } = require(process.env.HOME + '/.local/share/codex-toolchains/web-test-env/node_modules/playwright');
const { spawn } = require('node:child_process');
const { createInterface } = require('node:readline');
const { once } = require('node:events');
const assert = require('node:assert/strict');
const path = require('node:path');

(async () => {
  const server = spawn('python3', ['-B', '-u', '-c', String.raw`
import sys, time, threading
sys.path.insert(0, 'tests')
from test_forge_engine import ForgeBoard
from server import Handler, ThreadingHTTPServer
a=ForgeBoard()
try:
    a.setUp()
    a.app.raw['at']=int(time.time())
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as http:
        http.factory=a.app
        threading.Thread(target=http.serve_forever,daemon=True).start()
        print(http.server_port)
        sys.stdin.readline()
        http.shutdown()
finally:
    a.doCleanups()
`], {cwd: path.join(__dirname, '..'), stdio: ['pipe','pipe','inherit']});
  let b;
  try {
    const [port] = await once(createInterface({input:server.stdout}), 'line');
    b=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true});
    const p=await b.newPage({viewport:{width:1440,height:900}});
    const errors=[];
    p.setDefaultTimeout(11000);
    p.on('pageerror',e=>errors.push(e.message));
    await p.goto('http://127.0.0.1:'+Number(port)+'/');
    const item=async()=>p.evaluate(async()=>(await fetch('/api/board').then(r=>r.json())).tickets[0]);
    await p.locator('#add').click();
    assert.equal(await p.locator('#pop textarea,#pop input,#pop select').count(),1);
    await p.locator('#pop textarea').fill('修复 demo 上限错误');
    await p.locator('#pop button.primary').click();
    await p.mouse.move(15,12);
    const card=p.locator('[data-card]').first();
    await card.filter({hasText:'独立验收通过'}).waitFor();
    const t=await item();
    assert.equal(t.stage,'confirm');
    assert.equal(t.pipeline.length,4);
    assert.equal(t.pipeline[2].agent,'Pi · Forge');
    assert.equal(t.pipeline[3].role,'独立验收');
    assert(!t.accepted);
    assert.equal(await p.locator('[data-card]').count(),1);
    await card.locator('h3').click();
    await p.locator('#drawer [data-act=tab]').filter({hasText:'派工与跟进'}).click();
    await p.locator('.handoffs').getByText('尚未合并',{exact:false}).first().waitFor();
    assert((await p.locator('.handoffs').innerText()).includes(t.pipeline[2].head.slice(0,8)));
    if (process.env.SCREEN) await p.screenshot({path:process.env.SCREEN,animations:'disabled'});
    await p.locator('.handoffs [data-act=delivery-proof]').click();
    assert((await p.locator('#delivery-proof').innerText()).includes('返回 false'));
    await p.locator('#drawer [data-act=tab]').filter({hasText:'派工与跟进'}).click();
    await p.locator('#drawer [data-act=launch]').first().click();
    await p.locator('#pop select[name=engine]').selectOption('Forge');
    assert(await p.locator('#forge-note').isVisible());
    assert(!(await p.locator('#writebox').isVisible()));
    await p.keyboard.press('Escape');
    await p.keyboard.press('Escape');
    await card.locator('[data-act=accept]').click();
    await p.waitForSelector('.complete [data-card]');
    assert.equal((await item()).stage,'complete');
    assert.deepEqual(errors,[]);
    console.log('一张工单、四步执行、未合并提示、真实 Git 版本和本人签收通过');
  } finally {
    if (b) await b.close();
    server.stdin.end();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
