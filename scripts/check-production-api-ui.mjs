import { chromium } from "playwright";
import { waitForDeployedVersion } from "./production-version.mjs";

const productionUrl =
  process.env.PRODUCTION_API_URL ||
  "https://fastapi-sample.fastapicloud.dev/api";
const expectedVersion = (
  process.env.EXPECTED_VERSION ||
  process.env.EXPECTED_MASTER_VERSION ||
  ""
).trim();

if (!/^\d+\.\d+\.\d+$/.test(expectedVersion)) {
  throw new Error(
    `EXPECTED_VERSION must be a semantic version, got ${JSON.stringify(expectedVersion)}`,
  );
}

const waitMs = Number(process.env.DEPLOY_WAIT_SECONDS || "300") * 1000;
const pollMs = 30_000;

const browser = await chromium.launch({ headless: true });
try {
  const page = await browser.newPage();
  const readVersion = async () => {
    const response = await page.goto(productionUrl, {
      waitUntil: "domcontentloaded",
      timeout: 30_000,
    });
    if (!response) {
      throw new Error(`No HTTP response received from ${productionUrl}`);
    }
    if (!response.ok()) {
      throw new Error(
        `Production UI returned HTTP ${response.status()} for ${productionUrl}`,
      );
    }
    const versionText = (
      await page.locator(".hero .subtitle").innerText()
    ).trim();
    const match = versionText.match(/\b(\d+\.\d+\.\d+)\b/);
    if (!match) {
      throw new Error(
        `Could not extract the production version from ${JSON.stringify(versionText)}`,
      );
    }
    return match[1];
  };

  console.log(`Expected source version: ${expectedVersion}`);
  const deployedVersion = await waitForDeployedVersion(readVersion, {
    expected: expectedVersion,
    waitMs,
    pollMs,
    sleep: (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
  });
  console.log(`Production UI version: ${deployedVersion}`);
} finally {
  await browser.close();
}
