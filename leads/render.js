// Load sites in a real browser: does the page fit a phone, and what does it look like on a desktop?
// Usage: node render.js list.json outdir part parts [tabs] [phone]      (list: [[id, url], ...]; phone = no desktop screenshot)
const { chromium } = require('playwright');
const fs = require('fs');
const [,, listFile, out, part, parts, tabs, phoneOnly] = process.argv;
const list = JSON.parse(fs.readFileSync(listFile)).filter((_, i) => i % +parts === +part);
(async () => {
  const start = () => chromium.launch({ args: ['--disable-dev-shm-usage', '--disable-gpu'] });
  let b = await start();
  const queue = list.filter(([id]) => !fs.existsSync(`${out}/${id}.json`));
  const again = {};
  const block = types => route => types.includes(route.request().resourceType()) ? route.abort() : route.continue();
  const one = async ([id, url]) => {
    if (fs.existsSync(`${out}/${id}.json`)) return;
    const r = { url };
    if (!b.isConnected()) b = await start();  // a heavy page can take the whole browser down
    try {
      const m = await b.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 1,
        userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1' });
      const p = await m.newPage();
      await p.route('**/*', block(['image', 'media', 'font']));
      try {
        await p.goto(url, { timeout: 14000, waitUntil: 'domcontentloaded' });
        await p.waitForTimeout(600);
        // layoutWidth 390 = fits a phone, about 980 = no mobile version; innerWidth above that = something sticks out
        [r.layoutWidth, r.innerWidth] = await p.evaluate(() => [document.documentElement.clientWidth, window.innerWidth]);
        r.words = await p.evaluate(() => (document.body ? document.body.innerText : '').split(/\s+/).filter(Boolean).length);
      } catch (e) { r.mobileError = String(e).slice(0, 160); }
      await m.close();
      if (!phoneOnly) {
        const d = await b.newContext({ viewport: { width: 1200, height: 800 }, locale: 'de-CH' });
        const q = await d.newPage();
        await q.route('**/*', block(['media']));
        try {
          await q.goto(url, { timeout: 14000, waitUntil: 'load' });
        } catch (e) { r.desktopError = String(e).slice(0, 160); }
        try {
          await q.waitForTimeout(1200);
          await q.screenshot({ path: `${out}/${id}.jpg`, type: 'jpeg', quality: 60, timeout: 10000 });
        } catch (e) { r.shotError = String(e).slice(0, 160); }
        await d.close();
      }
    } catch (e) { r.error = String(e).slice(0, 160); }
    if (JSON.stringify(r).includes('has been closed') && !(id in again)) { again[id] = 1; queue.push([id, url]); return; }
    fs.writeFileSync(`${out}/${id}.json`, JSON.stringify(r));
  };
  await Promise.all(Array.from({ length: +(tabs || 5) }).map(async () => { while (queue.length) await one(queue.shift()); }));
  await b.close();
  console.log(`part ${part}: done`);
})();
