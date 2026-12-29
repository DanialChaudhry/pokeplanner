import React from "react";
import { expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import Matchup from "./Matchup";
import { remainingHealth } from "./matchupDisplay";

// Supply an observed member and use distinct names to test switching both sides.
function member(id) {
  return {
    id,
    nickname: id,
    species_id: 393,
    level: 10,
    location: "party",
    types: ["water"],
    status: "healthy",
    hp: 32,
    stats: { hp: 32 },
    stages: {
      attack: 0,
      defense: 0,
      speed: 0,
      special_attack: 0,
      special_defense: 0,
    },
  };
}

it("keeps both sides’ edits through switches and resets inactive members too", () => {
  render(
    <Matchup
      players={[member("Pip"), member("Bud")]}
      opponents={[member("Star"), member("Bat")]}
    />,
  );
  const player = within(screen.getByRole("article", { name: "Your side" }));
  const opponent = within(screen.getByRole("article", { name: "Opponent" }));
  const playerHp = player.getByRole("spinbutton", { name: "Your side HP" });
  const foeHp = opponent.getByRole("spinbutton", { name: "Opponent HP" });
  fireEvent.change(playerHp, { target: { value: "17" } });
  fireEvent.change(foeHp, { target: { value: "8" } });
  fireEvent.click(player.getByRole("button", { name: /Bud/ }));
  fireEvent.click(opponent.getByRole("button", { name: /Bat/ }));
  expect(playerHp).toHaveValue(32);
  expect(foeHp).toHaveValue(32);
  fireEvent.click(player.getByRole("button", { name: /Pip/ }));
  fireEvent.click(opponent.getByRole("button", { name: /Star/ }));
  expect(playerHp).toHaveValue(17);
  expect(foeHp).toHaveValue(8);
  fireEvent.click(player.getByRole("button", { name: /Bud/ }));
  fireEvent.click(screen.getByRole("button", { name: "Reset HP and stages" }));
  fireEvent.click(player.getByRole("button", { name: /Pip/ }));
  expect(playerHp).toHaveValue(32);
  expect(foeHp).toHaveValue(32);
});

it("uses API priority order and toggles both selected roll sets below the Stats rows", async () => {
  // The slower opponent wins this turn because the server gives its move priority.
  const move = {
    kind: "move",
    name: "pound",
    slot: 0,
    type: "normal",
    category: "physical",
    priority: 0,
    power: 40,
    accuracy: 100,
    pp: 20,
    rolls: [8, 10],
    critical_rolls: [16, 20],
    range_fraction: [0.25, 0.3125],
    ko: 0,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      json: async () => ({
        player: { name: "Pip", moves: [move], effective: { speed: 58 } },
        opponent: {
          name: "Star",
          moves: [{ ...move, name: "quick-attack", priority: 1 }],
          effective: { speed: 28 },
        },
        order: [["opponent"]],
      }),
    })),
  );
  const { container } = render(
    <Matchup players={[member("Pip")]} opponents={[member("Star")]} />,
  );
  expect(await screen.findByText("Star moves first")).toBeInTheDocument();
  expect(
    screen.getByText(/58 Speed vs 28 · Move priority 0 vs 1/),
  ).toBeVisible();
  expect(screen.getAllByText("22–24 HP after a normal hit")).toHaveLength(2);
  const button = screen.getByRole("button", { name: /^Pound/ });
  const rolls = container.querySelector(".shared-rolls");
  const pair = container.querySelector(".match-pair");
  expect(pair.nextElementSibling).toBe(rolls);
  expect(pair.querySelectorAll(".stat-fold")).toHaveLength(2);
  expect(rolls).not.toBeVisible();
  fireEvent.click(button);
  expect(rolls).toBeVisible();
  expect(within(rolls).getAllByText("Critical rolls")).toHaveLength(2);
  expect(
    within(rolls).getByText(/Opponent’s move · Quick Attack/),
  ).toBeVisible();
  fireEvent.click(button);
  expect(rolls).not.toBeVisible();
});

it("clamps projected health at zero and scales the solid and hatched portions to max HP", () => {
  expect(remainingHealth(15, 30, [10, 19])).toEqual({
    projected: true,
    minimum: 0,
    maximum: 5,
    minimumWidth: 0,
    rangeWidth: 500 / 30,
  });
});
