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
from test_autopilot import Autopilot
from server import Handler, ThreadingHTTPServer
a=Autopilot()
try:
    a.setUp()
    a.mode('decision')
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
    await card.filter({hasText:'采用哪个阈值'}).waitFor();
    assert.equal((await item()).stage,'decide');
    await card.locator('[data-act=reply]').click();
    const reply=card.locator('.cardreply input');
    await reply.fill('选上限 7，照此修复');
    await reply.press('Enter');
    await p.mouse.move(16,12);
    await card.filter({hasText:'独立验收通过'}).waitFor();
    let t=await item();
    assert.deepEqual(t.runs.map(r=>r.role),['INTAKE','INTAKE','BUILD','PROVE']);
    assert.equal(t.stage,'confirm');
    assert(!t.accepted);
    await card.locator('[data-act=reply]').click();
    await reply.fill('改成最高优先级');
    await reply.press('Enter');
    await p.waitForSelector('.cell[data-pri="0"] [data-card]');
    assert.equal((await item()).runs.length,4);
    await card.locator('[data-act=accept]').click();
    await p.waitForSelector('.complete [data-card]');
    assert.equal((await item()).stage,'complete');
    assert.deepEqual(errors,[]);
    console.log('自动派工、决策就地回复、独立验收、优先级、用户签收通过');
  } finally {
    if (b) await b.close();
    server.stdin.end();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
