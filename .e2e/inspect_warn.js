const { chromium } = require('playwright-core');
(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:\\Users\\a3486\\AppData\\Local\\ms-playwright\\chromium-1254\\chrome-win64\\chrome.exe',
    headless: true, args: ['--no-sandbox'],
  });
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  await page.goto('https://18efcc7bfd05321c-111-187-43-179.serveousercontent.com/', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(1500);
  console.log('TITLE:', await page.title());
  console.log('TEXT:', (await page.textContent('body')).replace(/\s+/g, ' ').slice(0, 1200));
  console.log('LINKS:', await page.evaluate(() => [...document.querySelectorAll('a')].map(a => ({ text: a.textContent.trim().slice(0, 60), href: a.href }))));
  console.log('BUTTONS:', await page.evaluate(() => [...document.querySelectorAll('button')].map(b => b.textContent.trim().slice(0, 60))));
  console.log('COOKIES:', await page.context().cookies());
  await browser.close();
})();
