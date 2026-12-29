import React, { useState, useEffect } from "react";
import { get } from "./api";
import { Field, Errors } from "./components";

// Turn a move identifier into its display name, preserving X-Scissor's spelling.
export const moveLabel = (move) =>
  move === "x-scissor"
    ? "X-Scissor"
    : move.replaceAll("-", " ").replace(/\b\w/g, (c) => c.toUpperCase());

// Translate one engine event into a replay line with any reported chance or HP change.
function describe(event, name) {
  const actor = name(event.pokemon);
  switch (event.event) {
    case "ai_choices": {
      const options = Object.entries(event.options);
      return (
        (options.length > 1 ? "Random AI choice · " : "AI choice · ") +
        options
          .map(
            ([name, p]) =>
              moveLabel(name) + " " + Number((100 * p).toFixed(2)) + "%",
          )
          .join(" / ")
      );
    }

    case "action":
      if (event.skipped)
        return (
          actor +
          " could not act" +
          (event.move ? " · " + moveLabel(event.move) : "")
        );
      if (!event.move) return actor + " switched out";
      return (
        actor +
        " used " +
        moveLabel(event.move) +
        (event.accuracy < 100
          ? " · " +
            event.accuracy +
            "% hit / " +
            (100 - event.accuracy) +
            "% miss"
          : "") +
        (event.pp == null ? "" : " · PP " + event.pp + " → " + (event.pp - 1))
      );

    case "damage":
    case "recoil":
      if (event.event === "damage" && event.damage === 0)
        return name(event.target) + " was immune · 0 HP lost";
      return (
        name(event.target ?? event.pokemon) +
        " lost " +
        event.damage +
        " HP" +
        (event.critical ? " · Critical hit" : "") +
        (event.event === "recoil" ? " from recoil" : "") +
        " · " +
        (event.hp_after + event.damage) +
        " → " +
        event.hp_after +
        " HP" +
        (event.event === "recoil" && !event.hp_after ? " · Fainted" : "")
      );

    case "stat":
      return (
        actor +
        " · " +
        event.stat +
        " stage " +
        event.before +
        " → " +
        event.after
      );

    case "speed_tie":
      return (
        "Speed tie · 50% each · " +
        (event.player_first ? "You" : "Opponent") +
        " moved first"
      );

    case "replacement":
      return actor + " entered after a faint";
    case "switch":
      return actor + " switched in";
    case "faint":
      return actor + " fainted";
    case "miss":
      return actor + " missed with " + moveLabel(event.move);
    case "no_effect":
      return "No effect";
    default:
      return event.event;
  }
}

// Group the ordered events by turn and resolve combatant IDs against both teams.
function Timeline({ battle }) {
  const names = new Map(
    [...battle.player, ...battle.opponent].map((p) => [
      p.id,
      battle.names?.[p.id] || p.nickname || p.id,
    ]),
  );

  // Fall back to the event ID if the replay has no display name for that member.
  const name = (id) => names.get(id) || id;

  const turns = Array.from({ length: battle.turns }, () => []);
  for (const event of battle.events) turns[event.turn - 1].push(event);

  return (
    <>
      <h4>
        {battle.outcome === "win" ? "Win" : "Wipe"} · {battle.turns} turns ·{" "}
        {battle.survivors.length} survived
      </h4>
      {[
        ["Your team", battle.player],
        ["Opponent", battle.opponent],
      ].map(([label, team]) => (
        <p key={label}>
          <b>{label}</b> ·{" "}
          {team
            .map((p) => name(p.id) + " " + p.hp + "/" + p.stats.hp)
            .join(" · ")}
        </p>
      ))}
      {turns.map((events, i) => (
        <section className="replay-turn" key={i}>
          <h4>Turn {i + 1}</h4>
          {events.map((event, j) => (
            <div key={j} className={event.side || event.event}>
              {event.side && (
                <small>{event.side === "player" ? "You" : "Opponent"} · </small>
              )}
              {describe(event, name)}
              {event.scores && (
                <details>
                  <summary>AI scores before actions</summary>
                  <p>
                    {Object.entries(event.scores)
                      .map(
                        ([move, scores]) =>
                          moveLabel(move) + " " + scores.join(" or "),
                      )
                      .join(" · ")}
                  </p>
                  <small>
                    The trainer chooses among the highest scores. Equal leaders
                    split the chance. Odds above include random score changes.
                  </small>
                </details>
              )}
            </div>
          ))}
        </section>
      ))}
      {battle.seed && <small>Trial seed {battle.seed}</small>}
    </>
  );
}

// Fetch a seeded trial or fixed-roll plan for the selected opening.
export default function Replay({ rows, initial, inline = false }) {
  // Trial indices share seeds across openings. When possible, start with a
  // seed where the first and last openings led to different outcomes.
  const changed =
    rows.length >= 2
      ? rows[0].trial_outcomes.findIndex(
          (v, i) => v !== rows.at(-1).trial_outcomes[i],
        )
      : -1;

  const [choice, setChoice] = useState(
      initial
        ? rows.findIndex((r) => r.analysis_id === initial.id)
        : rows.at(-1).custom
          ? rows.length - 1
          : 0,
    ),
    [mode, setMode] = useState(initial?.mode ?? "trial"),
    [trial, setTrial] = useState(Math.max(changed, 0)),
    [battle, setBattle] = useState(null),
    [error, setError] = useState(null);

  const row = rows[choice];
  const url =
    "analyses/" +
    row.analysis_id +
    "/trials/" +
    (mode === "trial" ? trial : "0?mode=" + mode);

  // A previous request may finish after the user selects a different opening.
  useEffect(() => {
    let active = true;
    setBattle(null);
    setError(null);
    get(url)
      .then((data) => {
        if (active) setBattle(data);
      })
      .catch((e) => {
        if (active) setError(e);
      });

    return () => {
      active = false;
    };
  }, [url]);

  return (
    <details className="panel replay" open>
      <summary>Turn-by-turn replay</summary>
      <Field label="Replay mode">
        <select value={mode} onChange={(e) => setMode(e.target.value)}>
          <option value="trial">Simulated trial</option>
          <option value="crits">Worst rolls · enemy always crits</option>
          <option value="no-crits">Worst rolls · no critical hits</option>
        </select>
      </Field>
      {mode !== "trial" && (
        <p className="muted">
          Searches moves and switches every turn for a deathless win with this
          lead. Accuracy is checked. Your damage roll is 85 without crits.
          Theirs is 100
          {mode === "crits" ? " with crits unless blocked" : " without crits"}.
          A guarantee covers all modeled AI choices, accuracy checks and speed
          ties. A possible line may require favorable choices. The search is
          limited.
        </p>
      )}
      {mode === "trial" && changed >= 0 && (
        <p className="muted">
          Trial {changed} ends differently. Switch openings to compare the same
          seed.
        </p>
      )}
      {!inline && rows.length > 1 && (
        <div className="segments">
          {rows.map((r, i) => (
            <button
              type="button"
              key={r.analysis_id}
              aria-pressed={i === choice}
              onClick={() => setChoice(i)}
            >
              {r.move.includes(" ") ? r.move : moveLabel(r.move)}
            </button>
          ))}
        </div>
      )}
      {mode === "trial" && (
        <div className="actions">
          <Field label={"Trial (0–" + (row.trials - 1) + ")"}>
            <input
              type="number"
              min={0}
              max={row.trials - 1}
              value={trial}
              onChange={(e) => {
                const n = e.target.valueAsNumber;
                if (Number.isInteger(n) && n >= 0 && n < row.trials)
                  setTrial(n);
              }}
              onFocus={(e) => e.target.select()}
            />
          </Field>
          {Object.entries(row.example_trials || {}).map(([label, n]) => (
            <button
              type="button"
              className="secondary"
              key={label}
              onClick={() => setTrial(n)}
            >
              {label.replaceAll("_", " ")} · {n}
            </button>
          ))}
        </div>
      )}
      <Errors error={error} />
      {battle ? (
        <>
          {battle.recommendation && (
            <div className="notice" role="status">
              <b>
                Opening for {battle.names[battle.player[0].id]} ·{" "}
                {battle.recommendation.startsWith("Switch ")
                  ? battle.recommendation
                  : moveLabel(battle.recommendation)}
              </b>
              <p>
                {battle.guaranteed
                  ? "Guaranteed deathless under these rolls. One possible opponent sequence is shown."
                  : battle.survivors.length === battle.player.length
                    ? "Possible deathless win only. No guarantee found. Check AI odds, accuracy and speed ties below."
                    : "Not guaranteed · Best win found · " +
                      battle.survivors.length +
                      " survive. The limited search may miss a safer line."}
              </p>
            </div>
          )}
          <Timeline battle={battle} />
        </>
      ) : (
        !error && (
          <p role="status">
            {mode === "trial"
              ? "Loading trial…"
              : "Searching for a deathless line…"}
          </p>
        )
      )}
    </details>
  );
}
