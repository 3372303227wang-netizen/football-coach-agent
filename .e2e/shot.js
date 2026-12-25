const { chromium } = require('playwright-core');
const path = require('path');

const OUT = process.argv[2] || path.join(__dirname, 'shots');
const URL = 'http://127.0.0.1:8000/';

(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:\\Users\\a3486\\AppData\\Local\\ms-playwright\\chromium-1254\\chrome-win64\\chrome.exe',
    headless: true,
    args: ['--no-sandbox'],
  });
  const page = await browser.newPage({ viewport: { width: 1440, height: 950 } });
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
  await page.goto(URL, { waitUntil: 'networkidle' });
  await page.waitForTimeout(1200);
  await page.screenshot({ path: path.join(OUT, '01-dashboard.png'), fullPage: true });

  const pages = [
    ['02-scout', '对手分析'],
    ['03-recruit', '引援辅助'],
    ['04-lineup', '排兵布阵'],
    ['05-simulation', '比赛模拟'],
    ['06-reports', '战术手册'],
  ];
  for (const [file, label] of pages) {
    await page.click(`button.nav-item:has-text("${label}")`);
    await page.waitForTimeout(1800);
    if (label === '比赛模拟') {
      // trigger tactical run
      const btn = page.locator('button:has-text("推演最佳调整")');
      if (await btn.count()) { await btn.click(); await page.waitForTimeout(1600); }
    }
    await page.screenshot({ path: path.join(OUT, `${file}.png`), fullPage: true });
  }
  console.log('errors:', errors.length ? errors.join('\n') : 'none');
  await browser.close();
})();
