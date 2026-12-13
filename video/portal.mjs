import puppeteer from "puppeteer-core";
const [chrome, out, user, pass] = process.argv.slice(2);
const browser = await puppeteer.launch({ executablePath: chrome, args: ["--no-sandbox"] });
const page = await browser.newPage();
await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
async function open(url) {
  await page.goto(url, { waitUntil: "networkidle0", timeout: 120000 });
  if (await page.$("input[name=IRISPassword]")) {
    await page.type("input[name=IRISUsername]", user);
    await page.type("input[name=IRISPassword]", pass);
    await Promise.all([page.waitForNavigation({ waitUntil: "networkidle0", timeout: 120000 }), page.keyboard.press("Enter")]);
  }
}
await open("http://127.0.0.1:52773/csp/sc/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=Giftline/Sam%20Monday%20Morning.dashboard");
await new Promise(r => setTimeout(r, 12000));
await page.screenshot({ path: `${out}/dashboard.png` });
await open("http://127.0.0.1:52773/csp/sc/EnsPortal.ProductionConfig.zen?$NAMESPACE=SC&PRODUCTION=SC.Core.BP.SCDefaultProduction");
await new Promise(r => setTimeout(r, 6000));
await page.screenshot({ path: `${out}/production.png` });
await browser.close();
