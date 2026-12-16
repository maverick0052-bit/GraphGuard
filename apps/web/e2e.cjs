/* Local browser smoke: API and web servers must already be running. */
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");

const chrome = process.env.GRAPHGUARD_CHROME_PATH || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";

async function main() {
  const browser = await chromium.launch({ executablePath: chrome, headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto("http://127.0.0.1:3000", { waitUntil: "networkidle" });
    await page.getByRole("heading", { name: "Change request" }).waitFor();
    await page.getByRole("button", { name: "Index registered repos" }).click();
    await page.getByText("Job: succeeded").waitFor({ timeout: 60000 });
    await page.getByRole("button", { name: "Retrieve evidence" }).click();
    await page.getByRole("button", { name: "Open evidence ↗" }).first().waitFor();
    await page.getByRole("button", { name: "Open evidence ↗" }).first().click();
    await page.getByRole("dialog", { name: "Source evidence" }).waitFor();
    await page.getByRole("button", { name: "Close" }).click();
    await page.getByRole("button", { name: "Compare both, no model" }).click();
    await page.getByText(/Reference: \d+ estimated tokens/).waitFor();
    await page.getByRole("button", { name: "Generate plan" }).click();
    await page.getByText("Fixture/demo provider").waitFor();
    if (process.env.GRAPHGUARD_CAPTURE_SCREENSHOT) {
      await page.screenshot({ path: process.env.GRAPHGUARD_CAPTURE_SCREENSHOT, fullPage: true });
    }
    await page.getByRole("button", { name: "Inject invalid file claim and revalidate" }).click();
    await page.getByText("UNRELATED_EVIDENCE").last().waitFor();
    assert.equal(errors.length, 0, `Browser errors: ${errors.join("; ")}`);
    console.log("GraphGuard browser flow passed: index, retrieve, source, context comparison, plan, invalid claim rejection");
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
