// Render one frame of a headless Chrome / WebGL page. Generic: the page decides what frame N looks like.
const puppeteer = require('puppeteer');

const [baseUrl, frame, outPath] = process.argv.slice(2);
if (!baseUrl || !frame || !outPath) {
  console.error('usage: node chrome_frame.js <base-url> <frame> <out.png>');
  process.exit(2);
}

(async () => {
  const browser = await puppeteer.launch({
    headless: 'new',
    args: [
      '--no-sandbox',
      '--disable-dev-shm-usage',
      '--use-gl=angle',
      '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader',
      '--hide-scrollbars',
    ],
  });
  try {
    const page = await browser.newPage();
    await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
    const url = new URL(baseUrl);
    url.searchParams.set('frame', String(frame));
    url.searchParams.set('capture', '1');
    await page.goto(url.toString(), { waitUntil: 'networkidle0', timeout: 120000 });
    await page.waitForFunction('window.__frameReady === true', { timeout: 120000 }).catch(() => {});
    await page.screenshot({ path: outPath, type: 'png' });
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err && err.message ? err.message : String(err));
  process.exit(1);
});
