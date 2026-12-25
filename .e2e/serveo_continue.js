const { chromium } = require('playwright-core');
(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:\\Users\\a3486\\AppData\\Local\\ms-playwright\\chromium-1254\\chrome-win64\\chrome.exe',
    headless: true, args: ['--no-sandbox'],
  });
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
  await page.goto('https://18efcc7bfd05321c-111-187-43-179.serveousercontent.com/', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(1500);
  console.log('TITLE1:', await page.title());
  const cont = page.locator('button:has-text("Continue to Site")');
  if (await cont.count()) {
    await cont.first().click();
    await page.waitForTimeout(4000);
  }
  console.log('TITLE2:', await page.title());
  console.log('COOKIES:', JSON.stringify(await page.context().cookies()));
  console.log('TEXT:', (await page.textContent('body')).replace(/\s+/g, ' ').slice(0, 300));
  console.log('NAV:', await page.locator('button.nav-item').count());
  await page.screenshot({ path: 'C:\\Users\\a3486\\Documents\\deepseek-harness\\default-workspace\\football-coach-agent\\.e2e\\serveo_after.png' });
  console.log('ERRORS:', errors.length ? errors.join('\n') : 'none');
  await browser.close();
})();
