const { chromium } = require('playwright-core');
(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:\\Users\\a3486\\AppData\\Local\\ms-playwright\\chromium-1254\\chrome-win64\\chrome.exe',
    headless: true, args: ['--no-sandbox'],
  });
  const page = await browser.newPage({ viewport: { width: 1440, height: 950 }, locale: 'zh-CN' });
  await page.goto('https://cloud.tencent.com/act/pro/lighthouse', { waitUntil: 'domcontentloaded', timeout: 60000 }).catch(e => console.log('goto err', e.message));
  await page.waitForTimeout(6000);
  const text = (await page.textContent('body').catch(() => '')).replace(/\s+/g, ' ');
  console.log('URL:', page.url());
  console.log('TEXT:', text.slice(0, 3000));
  await browser.close();
})();
