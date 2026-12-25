const { chromium } = require('playwright-core');
const path = require('path');

const URL = process.argv[2] || 'https://18efcc7bfd05321c-111-187-43-179.serveousercontent.com/';
const OUT = process.argv[3] || path.join(__dirname, 'public-shots');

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
  await page.goto(URL, { waitUntil: 'domcontentloaded', timeout: 90000 });
  await page.waitForSelector('button.nav-item', { timeout: 90000 });
  await page.waitForTimeout(2500);
  const title = await page.title();
  const bodyLen = (await page.textContent('body')).length;
  await page.screenshot({ path: path.join(OUT, 'public-dashboard.png'), fullPage: true });

  const pages = [
    ['public-scout', '对手分析'],
    ['public-recruit', '引援辅助'],
    ['public-lineup', '排兵布阵'],
    ['public-simulation', '比赛模拟'],
    ['public-reports', '战术手册'],
  ];
  for (const [file, label] of pages) {
    const btn = page.locator(`button.nav-item:has-text("${label}")`);
    if (await btn.count()) {
      await btn.first().click();
      await page.waitForTimeout(2000);
      await page.screenshot({ path: path.join(OUT, `${file}.png`), fullPage: true });
    } else {
      errors.push('nav missing: ' + label);
    }
  }
  console.log(JSON.stringify({ title, bodyLen, errors }, null, 2));
  await browser.close();
})();
