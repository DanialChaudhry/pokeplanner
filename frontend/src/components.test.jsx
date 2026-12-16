import React from "react";
import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import PokemonForm from "./PokemonForm";
import { Metrics, SimulationResult } from "./Results";
import { blankPokemon, reviewPokemon, validatePokemon } from "./model";
const metadata = {
  species: [{ id: 393, name: "Piplup", types: ["water"] }],
  moves: [{ id: "water-gun", pp: 25 }],
  abilities: [{ id: "torrent" }],
  locations: ["party", "box", "dead"],
};
describe("review and observed entry", () => {
  it("does not fabricate observed stats or a starter", () => {
    render(
      <PokemonForm metadata={metadata} onSave={vi.fn()} onCancel={vi.fn()} />,
    );
    expect(screen.getByLabelText("Species")).toHaveValue("");
    expect(screen.getByLabelText("Current HP")).toHaveValue(null);
    expect(screen.getByLabelText("Maximum HP")).toHaveValue(null);
    expect(validatePokemon(blankPokemon())).not.toEqual([]);
  });
  it("defaults new members to full health and preserves deliberate changes", () => {
    render(
      <PokemonForm metadata={metadata} onSave={vi.fn()} onCancel={vi.fn()} />,
    );
    const hp = screen.getByLabelText("Current HP");
    const max = screen.getByLabelText("Maximum HP");
    fireEvent.change(max, { target: { value: "32" } });
    expect(hp).toHaveValue(32);
    fireEvent.change(hp, { target: { value: "9" } });
    fireEvent.change(max, { target: { value: "35" } });
    expect(hp).toHaveValue(9);
  });
  it("preserves source identity and requires unknown HP to be completed", () => {
    const p = reviewPokemon({
      ...blankPokemon(),
      id: "box-0:0",
      species_id: 393,
      personality: 17,
      ivs: [0, 0, 0, 0, 0, 0],
      level: null,
      hp: null,
      stats: null,
    });
    render(
      <PokemonForm
        initial={p}
        metadata={metadata}
        sourceLocked
        onSave={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("Species")).toBeDisabled();
    expect(screen.getByLabelText("Member ID")).toBeDisabled();
    expect(screen.getByLabelText("Current HP")).toHaveValue(null);
    expect(p.personality).toBe(17);
    expect(p.location).toBe("unreviewed");
  });
  it("rejects dead members with positive health", () => {
    const p = { ...blankPokemon(), location: "dead", hp: 10 };
    expect(validatePokemon(p)).toContain(
      "A dead member must have zero current HP.",
    );
  });
  it("renders backend uncertainty without deriving new probabilities", () => {
    render(
      <Metrics
        result={{
          win_probability: 0.75,
          deathless_win_probability: 0.5,
          wipe_probability: 0.25,
          expected_deaths: 0.25,
          trials: 4,
          seed: 42,
          ci95: { win: [0.3, 0.95] },
        }}
      />,
    );
    expect(screen.getByText("75.0%")).toBeInTheDocument();
    expect(screen.getByText("95% CI 30.0%–95.0%")).toBeInTheDocument();
  });
});
it("keeps 64-bit trial seeds intact and explains a first loss", () => {
  render(
    <SimulationResult
      roster={[{ id: "starter", nickname: "Pip" }]}
      metadata={metadata}
      result={{
        trials: 10,
        failure_paths: [
          { seed_text: "18446744073709551615", trial: 1, outcome: "wipe" },
        ],
        failure_scenarios: [
          {
            member_id: "starter",
            move: "quick-attack",
            critical: true,
            trials: 2,
            probability: 0.2,
          },
        ],
      }}
    />,
  );
  expect(
    screen.getByText(/replay seed 18446744073709551615/),
  ).toBeInTheDocument();
  expect(
    screen.getByText(/a critical hit from quick attack/),
  ).toHaveTextContent(
    "Pip fell to a critical hit from quick attack in 2 of 10 trials (20.0%).",
  );
});
