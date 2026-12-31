const { chromium } = require(
  process.env.HOME + '/.local/share/codex-toolchains/web-test-env/node_modules/playwright',
);
(async () => {
  const browser = await chromium.launch({
    executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
  page.on('pageerror', (e) => console.log('ERROR', e.message));
  page.on('console', (e) => {
    if (e.type() === 'warning' || e.type() === 'error') console.log('CONSOLE', e.text().slice(0, 180));
  });
  await page.goto(process.env.URL || 'http://127.0.0.1:43822/');
  await page.waitForSelector('.grid', { timeout: 6000 });
  console.log(
    'cards',
    await page.locator('.card').count(),
    await page.locator('.stagehead').allTextContents(),
  );
  await page.screenshot({ path: '/tmp/factory-desktop.png' });
  await page.locator('.card').first().click();
  await page.screenshot({ path: '/tmp/factory-detail.png' });
  await page.keyboard.press('Escape');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: '/tmp/factory-mobile.png' });
  await browser.close();
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
