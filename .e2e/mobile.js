const { chromium } = require('playwright-core');
(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:\\Users\\a3486\\AppData\\Local\\ms-playwright\\chromium-1254\\chrome-win64\\chrome.exe',
    headless: true, args: ['--no-sandbox'],
  });
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
  await page.goto('https://tzpthe-ip-111-187-43-179.tunnelmole.net/', { waitUntil: 'domcontentloaded', timeout: 90000 });
  await page.waitForSelector('button.nav-item', { state: 'attached', timeout: 90000 });
  await page.waitForTimeout(2500);
  await page.screenshot({ path: process.argv[2] + '/mobile-dashboard.png', fullPage: true });
  console.log(JSON.stringify({ title: await page.title(), errors }, null, 2));
  await browser.close();
})();

