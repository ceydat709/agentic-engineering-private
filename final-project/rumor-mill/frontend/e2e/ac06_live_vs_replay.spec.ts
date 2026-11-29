// AC-6 (target: fake backend): the graph shown live, through a forced
// reconnect, equals the graph rebuilt from saved events.
import { expect, test } from "@playwright/test";

const byId = (xs: { id: string }[]) => Object.fromEntries(xs.map((x) => [x.id, x]));

test("live graph survives a reconnect and matches the replayed graph", async ({ page, request }) => {
  await page.goto("/");
  await page.getByPlaceholder("Enter one factual claim…").fill("The Great Wall of China is visible from space with the naked eye.");
  await page.getByRole("button", { name: "Investigate" }).click();

  // Wait until some events have arrived, then drop the connection mid-run.
  await expect.poll(async () => page.evaluate(() => (window as any).__rumorMill?.events ?? 0)).toBeGreaterThan(5);
  const before = await page.evaluate(() => (window as any).__rumorMill.events);
  await page.evaluate(() => (window as any).__rumorMill.drop()); // cut the stream mid-run
  await expect.poll(async () => page.evaluate(() => (window as any).__rumorMill.reconnects)).toBeGreaterThanOrEqual(1);

  await expect.poll(async () => page.evaluate(() => (window as any).__rumorMill?.status), { timeout: 60_000 }).toBe("completed");
  const ui = await page.evaluate(() => (window as any).__rumorMill);
  expect(ui.events).toBeGreaterThan(before);
  expect(ui.reconnects).toBeGreaterThanOrEqual(1); // the connection really dropped and came back

  const saved = await (await request.get(`http://127.0.0.1:8001/api/investigations/${ui.invId}/graph`)).json();
  expect(byId(ui.graph.nodes)).toEqual(byId(saved.nodes));
  expect(byId(ui.graph.edges)).toEqual(byId(saved.edges));

  // A document is never shown supporting the claim without an evidence node in between.
  expect(ui.graph.edges.filter((e: any) => e.target === "claim" && e.source.startsWith("src_"))).toEqual([]);

  // Reopening the run from saved events gives the same graph again (FR-23).
  await page.reload();
  await page.locator("select").nth(1).selectOption(ui.invId);
  await expect.poll(async () => page.evaluate(() => (window as any).__rumorMill?.status)).toBe("completed");
  const reopened = await page.evaluate(() => (window as any).__rumorMill.graph);
  expect(byId(reopened.nodes)).toEqual(byId(saved.nodes));
});
