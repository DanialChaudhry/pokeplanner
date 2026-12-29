import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import path from "node:path";

// Enter a complete member through the same form used for manual roster creation.
async function member(page, nickname = "Pip") {
  await page.getByLabel("Species", { exact: true }).selectOption("393");
  await page.getByLabel("Nickname", { exact: true }).fill(nickname);
  await page.getByLabel("Level", { exact: true }).fill("10");
  await page.getByLabel("Ability", { exact: true }).selectOption("torrent");

  for (const [label, value] of Object.entries({
    "Maximum HP": "32",
    attack: "16",
    defense: "17",
    "special attack": "20",
    "special defense": "18",
    speed: "14",
  }))
    await page.getByLabel(label, { exact: true }).fill(value);
  await expect(page.getByLabel("Current HP", { exact: true })).toHaveValue(
    "32",
  );
  await page.getByRole("button", { name: "Add move", exact: true }).click();
  await page.getByLabel("Move 1", { exact: true }).selectOption("water-gun");
  await page.getByLabel("PP 1", { exact: true }).fill("25");
  await page.getByRole("button", { name: "Apply member", exact: true }).click();
}
test("manual roster, revision conflict, simulation, actions and campaign use real API", async ({
  page,
  request,
}, info) => {
  await page.goto("/");
  await expect(page).toHaveTitle(/PokePlanner/);
  await expect(
    page.getByRole("button", { name: "PokePlanner dashboard" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: /Plan your run/ }),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Saved runs" })).toBeVisible();
  await page.screenshot({
    path: `.artifacts/${info.project.name}-dashboard.png`,
    fullPage: true,
  });
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Skip to main content" }),
  ).toBeFocused();
  await page.getByRole("button", { name: "Create a run", exact: true }).click();
  const id = `ui-${info.project.name}-${Date.now()}`;
  await page.getByLabel("Run ID", { exact: true }).fill(id);
  await page.getByRole("button", { name: "Add member", exact: true }).click();
  await member(page);
  await page.getByLabel("I have reviewed HP").check();
  await page.getByLabel("Reroll species already caught").check();
  await page.getByLabel(/Consumed encounters/).pressSequentially("Lake");
  await page.getByLabel(/Consumed encounters/).press("Enter");
  await page.getByLabel(/Consumed encounters/).pressSequentially("Forest");
  await page.getByRole("button", { name: "Save run", exact: true }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "revision 1" }),
  ).toBeVisible();
  const response = await request.get(`/api/v1/runs/${id}`);
  const run = await response.json();
  expect(run.consumed_encounters).toEqual(["Lake", "Forest"]);

  // Simulate a second editor saving while the browser still holds revision 1.
  run.revision = 2;
  await request.put(`/api/v1/runs/${id}`, { data: run });
  await page.getByRole("button", { name: "Save run", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Another revision was saved" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Keep my edits on latest revision" })
    .click();
  await page.getByRole("button", { name: "Save run", exact: true }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "revision 3" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Battle", exact: true }).click();
  await page
    .getByRole("button", { name: /Synthetic sparring partner/ })
    .click();
  await page.getByLabel("Trials", { exact: true }).first().fill("10000");
  await page.getByRole("button", { name: "Simulate battle" }).click();
  await page.getByRole("button", { name: "Cancel simulation" }).click();
  await expect(
    page.getByRole("heading", { name: "Simulation cancelled" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Battle result" }),
  ).toHaveCount(0);
  await page.getByLabel("Trials", { exact: true }).first().fill("32");
  await page
    .getByRole("button", { name: "Simulate battle", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Simulation succeeded" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Individual survival" }),
  ).toBeVisible();
  await page.locator("#battle-result").screenshot({
    path: `.artifacts/${info.project.name}-results.png`,
  });
  await page.getByRole("button", { name: "Rank opening actions" }).click();
  await expect(
    page.getByRole("heading", { name: "Ranked opening actions" }),
  ).toBeVisible();
  await page.screenshot({
    path: `.artifacts/${info.project.name}-battle.png`,
    fullPage: true,
  });
  const a = await new AxeBuilder({ page }).analyze();
  expect(a.violations).toEqual([]);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.getByRole("button", { name: "Recommend teams" }).click();
  await expect(page.getByRole("heading", { name: "Lead: Pip" })).toBeVisible();
  await page.getByRole("link", { name: "Planning", exact: true }).click();
  await page
    .getByRole("button", { name: /Synthetic sparring partner/ })
    .click();
  await page
    .getByRole("button", { name: "Add selected trainer to horizon" })
    .click();
  await page.getByLabel("Trials", { exact: true }).fill("8");
  await page
    .getByRole("button", { name: "Analyze campaign", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Conditional battle horizon" }),
  ).toBeVisible();
  await page.getByLabel("Carry HP, PP and losses").check();
  await page
    .getByRole("button", { name: "Add selected trainer to horizon" })
    .click();
  await page.getByRole("button", { name: "Analyze campaign" }).click();
  await expect(
    page.getByRole("heading", { name: "Consecutive battle results" }),
  ).toBeVisible();
  await expect(page.getByText(/8 reached/)).toHaveCount(2);
  await page
    .getByRole("button", { name: "counterfactual", exact: true })
    .click();
  await page
    .getByLabel("Living member to remove")
    .selectOption(run.roster[0].id);
  await page
    .getByRole("button", { name: "Analyze counterfactual", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "No eligible team remains" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "encounters", exact: true }).click();
  await expect(page.getByLabel("Species-only duplicate rerolls")).toBeChecked();
  await page.getByLabel("Species-only duplicate rerolls").uncheck();
  await page.getByRole("button", { name: "Add route" }).click();
  await page.getByLabel("Route ID 1").fill("Canal");
  await page.getByLabel("Method 1").fill("Surf");
  await page.getByLabel("Time 1").fill("Day");
  await page.getByRole("button", { name: "Add encounter candidate" }).click();
  await member(page, "Marina");
  await page.getByRole("button", { name: "Analyze encounters" }).click();
  await expect(
    page.getByRole("heading", { name: "Conditional encounter value" }),
  ).toBeVisible();
  await expect(page.getByText("Canal", { exact: true })).toBeVisible();
});
test("save upload persists draft, reopens and atomically reviews through real API", async ({
  page,
}, info) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Save review", exact: true }).click();
  await page
    .getByLabel("Upload .sav file")
    .setInputFiles(path.resolve(".artifacts/synthetic.sav"));
  await expect(
    page.getByRole("heading", { name: "2 records to review" }),
  ).toBeVisible();
  const draft = await page.getByLabel("Reopen draft ID").inputValue();
  await page.reload();
  await page.getByRole("link", { name: "Save review", exact: true }).click();
  await page.getByLabel("Reopen draft ID").fill(draft);
  await page.getByRole("button", { name: "Reopen draft", exact: true }).click();
  await page.getByRole("button", { name: "Review / include record 1" }).click();
  await page.getByLabel("Location", { exact: true }).selectOption("party");
  await page.getByLabel("Nickname", { exact: true }).fill("Imported Pip");
  await page.getByRole("button", { name: "Apply member", exact: true }).click();
  await page.getByRole("button", { name: "Review / include record 2" }).click();
  await page.getByLabel("Use calculated level and stats").check();
  await expect(page.getByLabel("Maximum HP")).toBeDisabled();
  await expect(page.getByLabel("Current HP", { exact: true })).toHaveValue("");
  await page.getByLabel("Current HP", { exact: true }).fill("10");
  await page.getByLabel("Status", { exact: true }).selectOption("healthy");
  await page.getByLabel("Location", { exact: true }).selectOption("box");
  await page.getByRole("button", { name: "Apply member" }).click();
  await page
    .getByLabel("New run ID")
    .fill(`import-${info.project.name}-${Date.now()}`);
  await page.getByLabel("I reviewed every record").check();
  await page
    .getByRole("button", { name: "Commit review", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Review already committed" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Open reviewed run" }).click();
  await expect(
    page.getByRole("heading", { name: "Imported Pip", exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: `.artifacts/${info.project.name}-imported-roster.png`,
    fullPage: true,
  });
});

test("demo compares the same seeded matchup at low and full HP", async ({
  page,
}, info) => {
  await page.goto("/");
  await page.getByRole("button", { name: /demo-training/ }).click();
  await expect(page.getByRole("button", { name: "Edit Piplup" })).toBeVisible();

  // Run the demo battle using the roster's current HP for this comparison.
  async function simulate() {
    await page.getByRole("link", { name: "Battle", exact: true }).click();
    await page
      .getByRole("button", { name: /Synthetic sparring partner/ })
      .click();
    await page
      .getByRole("button", { name: "Simulate battle", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "Battle result" }),
    ).toBeVisible();
  }

  await simulate();
  await page.locator(".trainer-match summary").first().click();
  await page.getByRole("button", { name: /^Surf Water/ }).click();
  await page
    .getByRole("button", { name: /Set opening · Piplup with Surf/ })
    .click();
  await expect(page.getByLabel("Opening move or switch")).toHaveValue(
    JSON.stringify({ kind: "move", slot: 2 }),
  );
  await page
    .getByRole("button", { name: "Simulate battle", exact: true })
    .click();
  await expect(page.getByText(/No failure path was observed/)).toBeVisible();
  await page
    .locator("#battle-result")
    .screenshot({ path: `.artifacts/${info.project.name}-demo.png` });
  await page.getByRole("link", { name: "Roster", exact: true }).click();
  await page.getByRole("button", { name: "Edit Piplup" }).click();
  const hp = page.getByLabel("Current HP", { exact: true });
  await expect(hp).toHaveValue("32");
  await hp.fill("3");
  await page.getByRole("button", { name: "Apply member" }).click();
  await page.getByRole("button", { name: "Save run", exact: true }).click();
  await expect(page.getByText(/Saved demo-training/)).toBeVisible();
  await simulate();
  await expect(page.getByText(/fell to quick attack/)).toBeVisible();
  // Restore the example for the next viewport without sharing an in-memory fixture.
  await page.getByRole("link", { name: "Roster", exact: true }).click();
  await page.getByRole("button", { name: "Edit Piplup" }).click();
  await hp.fill("32");
  await page.getByRole("button", { name: "Apply member" }).click();
  await page.getByRole("button", { name: "Save run", exact: true }).click();
  await expect(page.getByText(/Saved demo-training/)).toBeVisible();
});
// Each result now opens its own replay. Compare sampled turns on the same seed.
async function openTrial(page, name) {
  const row = page.locator(".result-line").filter({ hasText: name });
  await row.getByRole("button").click({ timeout: 45000 });
  await page.getByLabel("Replay mode").selectOption("trial");
}

test("paired demos replay both openings on one seed", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Try a demo" }).click();
  await expect(page.locator(".fixture")).toHaveCount(9);
  await page.getByRole("button", { name: /2v2.*Close/ }).click();
  await page.getByRole("button", { name: "Show all 4 openings" }).click();
  await openTrial(page, /Water Gun/);
  await expect(page.getByText(/Buizel used Water Gun/).first()).toBeVisible();
  await expect(page.locator(".replay-turn").first()).toContainText("AI choice");
  await page.getByText("AI scores before actions").first().click();
  await expect(page.getByText(/Equal leaders split/).first()).toBeVisible();
  const seed = await page.getByText(/Trial seed/).innerText();
  await openTrial(page, /Growl/);
  await expect(page.getByText(/Buizel used Growl/).first()).toBeVisible();
  await expect(page.getByText(seed)).toBeVisible();
  await openTrial(page, /Lead with Buizel/);
  const mode = page.getByLabel("Replay mode");
  await mode.selectOption("crits");
  await expect(page.getByText(/Opening for Buizel/)).toBeVisible();
  await mode.selectOption("no-crits");
  await expect(page.getByText(/Opening for Buizel/)).toBeVisible();
  await page.locator(".replay > summary").click();
  await expect(mode).toBeHidden();
  await page.locator(".replay > summary").click();
  await mode.selectOption("trial");
  await expect(page.getByText(seed)).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});
test("plan a switch, adjust a matchup and replay a custom lead", async ({
  page,
}, info) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Try a demo" }).click();
  test.setTimeout(180000);
  await page.getByRole("button", { name: /5v5.*Medium/ }).click();
  const panel = page.locator(".matchup");
  const quake = panel.getByRole("button", { name: /Earthquake/ });
  await expect(quake).toContainText("HP");
  await panel.getByLabel("Your side HP", { exact: true }).fill("1");
  await expect(quake).toContainText("100.0%");
  await panel.locator(".player summary").click();
  await panel
    .getByLabel("Your side Defense stage", { exact: true })
    .selectOption("2");
  await expect(
    panel.locator(".player .match-stats").getByText("Defense", { exact: true }),
  ).toBeVisible();
  await panel.getByRole("button", { name: "Restore full HP" }).click();
  await expect(
    panel.getByLabel("Your side Defense stage", { exact: true }),
  ).toHaveValue("0");
  await panel.getByRole("button", { name: /Golbat Lv/ }).click();
  await expect(quake).toContainText("Immune");
  const simulate = panel.getByRole("button", {
    name: /Simulate · Golbat with Wing Attack/,
  });
  await expect(simulate).toBeEnabled({ timeout: 145000 });
  await page.getByRole("button", { name: /Show all .* openings/ }).click();
  await expect(
    page.locator(".result-line th").filter({ hasText: /Lead with/ }),
  ).toHaveCount(5);
  await panel.evaluate((element) => element.scrollIntoView({ block: "start" }));
  await panel.screenshot({
    path: `.artifacts/${info.project.name}-matchup.png`,
  });
  expect(
    (
      await new AxeBuilder({ page }).include(".matchup").analyze()
    ).violations.map((v) => v.id),
  ).toEqual([]);
  await openTrial(page, /Switch to Golbat/);
  await expect(page.locator(".replay-turn").first()).toContainText(
    "Golbat was immune",
  );
  await simulate.click();
  await page
    .getByRole("button", { name: /Show all 8 openings/ })
    .click({ timeout: 30000 });
  await openTrial(page, /Your plan · Golbat/);
  await expect(page.locator(".replay-turn").first()).toContainText(
    "Golbat used Wing Attack",
  );
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("deep links restore a run and preserve browser navigation", async ({
  page,
}) => {
  await page.goto("/battle");
  await page
    .getByRole("button", { name: "Open demo-training", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Battle simulator" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Planning" }).click();
  await expect(page).toHaveURL(/\/planning$/);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Campaign planner" }),
  ).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/\/battle$/);
  await page.goForward();
  await expect(page).toHaveURL(/\/planning$/);
  await page.goto("/roster");
  await expect(page.getByRole("button", { name: "Edit Piplup" })).toBeVisible();
  await page.goto("/saves");
  await expect(page.getByLabel("Upload .sav file")).toBeVisible();
  await page.getByRole("link", { name: "Dashboard" }).click();
  await expect(page).toHaveURL("http://127.0.0.1:5173/");
});

test("a standalone demo link works without a run library", async ({ page }) => {
  await page.route("**/api/v1/runs**", (route) => route.abort());
  await page.goto("/demos");
  await expect(page.getByRole("button", { name: /5v5.*Medium/ })).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Battle planner" }),
  ).toBeVisible();
});
