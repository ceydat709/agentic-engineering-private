import { expect, test } from "@playwright/test";

// The control plane end to end in the browser (keyless backend): a claim goes to both
// workers, the fan-in gate verifies their citations and accepts, and the Rumor Mill
// worker's run opens in the normal evidence graph.
test("two-worker check reaches the gate and links to the evidence graph", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Two-worker check" }).click();
  await page.getByLabel("Claim for the two-worker check").fill("The Great Wall of China is visible from space with the naked eye.");
  await page.getByRole("button", { name: "Check with both workers" }).click();
  await expect(page.locator(".job-detail .pill").first()).toHaveText("accepted", { timeout: 60_000 });
  await expect(page.locator(".job-detail")).toContainText("rumor_mill and agents_sdk agree on refuted");
  await expect(page.locator(".worker-card")).toHaveCount(2);
  await page.getByRole("button", { name: "Open the evidence graph" }).click();
  await expect(page.getByRole("heading", { name: "Evidence graph" })).toBeVisible();
  await expect(page.locator(".banner.good")).toContainText("completed", { timeout: 30_000 });
});
