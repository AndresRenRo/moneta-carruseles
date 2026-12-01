// Moneta · renderizador. node render.js jobs.json   |   node render.js --pdf pagina.html salida.pdf
const { chromium } = require('playwright');
const fs = require('fs'); const path = require('path');

(async () => {
  const browser = await chromium.launch();
  if (process.argv[2] === '--pdf') {
    const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
    await page.goto('file://' + path.resolve(process.argv[3]));
    await page.evaluate(async () => { await document.fonts.ready; });
    await page.waitForTimeout(200);
    await page.pdf({ path: process.argv[4], width: '1920px', height: '1080px', printBackground: true, preferCSSPageSize: true });
    await browser.close();
    return;
  }
  const jobs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const ctx = await browser.newContext({ viewport: { width: 1080, height: 1350 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  let avisos = 0;
  for (const j of jobs) {
    fs.mkdirSync(path.dirname(j.png), { recursive: true });
    await page.goto('file://' + j.html);
    await page.waitForFunction(() => window.__listo === true, null, { timeout: 15000 });
    const warn = await page.evaluate(() => window.__warn || []);
    if (warn.length) { avisos++; console.log('AVISO ' + path.basename(j.png) + ': ' + warn.join('; ')); }
    await page.screenshot({ path: j.png, clip: { x: 0, y: 0, width: j.w, height: j.h } });
  }
  await browser.close();
  console.log('listo: ' + jobs.length + ' láminas, ' + avisos + ' con aviso');
})();
