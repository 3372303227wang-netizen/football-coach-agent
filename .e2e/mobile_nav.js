const { chromium } = require('playwright-core');
(async () => {
  const base = process.argv[2] || 'http://127.0.0.1:8000/';
  const out = process.argv[3];
  const browser = await chromium.launch({
    executablePath: 'C:\\Users\\a3486\\AppData\\Local\\ms-playwright\\chromium-1254\\chrome-win64\\chrome.exe',
    headless: true, args: ['--no-sandbox'],
  });
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
  await page.goto(base, { waitUntil: 'domcontentloaded', timeout: 90000 });
  await page.waitForSelector('button.nav-item', { state: 'attached', timeout: 90000 });
  await page.waitForTimeout(2500);

  const toggle = page.locator('button.nav-toggle');
  console.log('toggle visible:', await toggle.isVisible());
  const steps = [
    ['scout', '对手分析'],
    ['recruit', '引援辅助'],
    ['lineup', '排兵布阵'],
    ['simulation', '比赛模拟'],
    ['reports', '战术手册'],
    ['dashboard', '球队总览'],
  ];
  for (const [key, title] of steps) {
    await toggle.click();
    await page.waitForTimeout(300);
    const item = page.locator('button.nav-item', { hasText: key === 'dashboard' ? '总览' : title }).first();
    await item.click();
    await page.waitForTimeout(2500);
    const h1 = await page.locator('.topbar h1').textContent();
    console.log(key, '-> h1:', h1.trim(), 'expected:', title, 'open:', await page.locator('.sidebar.open').count());
    if (key === 'lineup') await page.screenshot({ path: out + '/mobile-lineup.png', fullPage: true });
  }
  await page.screenshot({ path: out + '/mobile-dashboard2.png', fullPage: true });
  // sidebar open screenshot
  await toggle.click();
  await page.waitForTimeout(400);
  await page.screenshot({ path: out + '/mobile-menu.png' });
  console.log('ERRORS:', errors.length ? errors.join('\n') : 'none');
  await browser.close();
})();
