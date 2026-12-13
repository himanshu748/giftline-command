import puppeteer from "puppeteer-core";
const [chrome, out, user, pass] = process.argv.slice(2);
const browser = await puppeteer.launch({ executablePath: chrome, args: ["--no-sandbox", "--force-device-scale-factor=1"] });
const page = await browser.newPage();
await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
await page.goto("http://127.0.0.1:8080", { waitUntil: "networkidle0", timeout: 90000 });
await page.waitForFunction(() => document.querySelector("#actions")?.children.length > 0, { timeout: 90000 });
await new Promise(r => setTimeout(r, 1500));
await page.screenshot({ path: `${out}/tower-top.png` });
await page.screenshot({ path: `${out}/tower-full.png`, fullPage: true });
for (const [sel, name] of [[".panel.swap", "swap"], ["#actions", "actions"], ["#top-action", "top"], ["#metrics", "metrics"], ["#humidity", "humidity"], ["#supplier-table", "suppliers"], ["#native-proof", "proof"]]) {
  const el = await page.$(sel);
  if (el) await el.screenshot({ path: `${out}/${name}.png` });
}
// FEFO lot picker: submit the prefilled form
const btn = await page.$("#lot-form button");
if (btn) { await btn.click(); await page.waitForFunction(() => (document.querySelector("#lot-result")?.textContent || "").length > 20, { timeout: 30000 }); await new Promise(r => setTimeout(r, 800)); const f = await page.$("#lot-form"); const box = await f.evaluateHandle(e => e.closest("article,section,.panel")); await box.asElement().screenshot({ path: `${out}/fefo.png` }); }
// Native SCO dashboard (IRIS user portal)
const dash = `http://127.0.0.1:52773/csp/sc/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=Giftline/Sam%20Monday%20Morning.dashboard&IRISUsername=${encodeURIComponent(user)}&IRISPassword=${encodeURIComponent(pass)}`;
await page.goto(dash, { waitUntil: "networkidle0", timeout: 120000 });
await new Promise(r => setTimeout(r, 8000));
await page.screenshot({ path: `${out}/dashboard.png` });
// Interoperability production configuration in the SC namespace
await page.goto(`http://127.0.0.1:52773/csp/sc/EnsPortal.ProductionConfig.zen?$NAMESPACE=SC&PRODUCTION=SC.Core.BP.SCDefaultProduction`, { waitUntil: "networkidle0", timeout: 120000 });
await new Promise(r => setTimeout(r, 5000));
await page.screenshot({ path: `${out}/production.png` });
await browser.close();
