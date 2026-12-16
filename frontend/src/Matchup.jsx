import React, { useEffect, useState } from "react";
import { api, get } from "./api";
import { Errors, Field } from "./components";
import { displayName, pct, STAT_FIELDS } from "./model";
import { moveLabel } from "./Replay";
import "./matchup.css";

const statNames = ["HP", "Attack", "Defense", "Sp. Atk", "Sp. Def", "Speed"];
const stages = Array.from({ length: 13 }, (_, i) => i - 6);

// Request a preview after edits settle and expose results only for the current pair.
function usePreview(player, opponent) {
  const valid = [player, opponent].every(
    (p) => Number.isInteger(p.hp) && p.hp >= 1 && p.hp <= p.stats.hp,
  );
  const body = valid ? JSON.stringify({ player, opponent }) : null;
  const [response, setResponse] = useState({});
  const [attempt, retry] = useState(0);

  useEffect(() => {
    if (!body) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      api("/api/v1/matchups/preview", {
        method: "POST",
        body,
        signal: controller.signal,
      })
        .then((data) => setResponse({ body, attempt, data }))
        .catch((error) => {
          if (!controller.signal.aborted) setResponse({ body, attempt, error });
        });
    }, 100);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [body, attempt]);

  if (!valid)
    return {
      error: new Error("Enter a whole HP value from 1 to the maximum shown."),
    };
  return response.body === body && response.attempt === attempt
    ? { ...response, retry: () => retry(attempt + 1) }
    : {};
}

// Filter one roster and let the user change the combatant on that side.
function Team({ members, active, choose, metadata, side }) {
  const [query, setQuery] = useState("");
  const label = side === "player" ? "Your team" : "Opponent team";
  const visible = members.filter((p) =>
    [
      displayName(p, metadata),
      displayName({ ...p, nickname: "" }, metadata),
      p.location,
    ]
      .join(" ")
      .toLowerCase()
      .includes(query.toLowerCase()),
  );

  return (
    <div className="match-team">
      <b>{label}</b>
      {members.length > 6 && (
        <Field label="Search party and box">
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </Field>
      )}
      <div className="match-chips">
        {visible.map((p) => (
          <button
            key={p.id}
            type="button"
            aria-pressed={active.id === p.id}
            onClick={() => choose(p)}
          >
            {displayName({ ...p, nickname: "" }, metadata)}
            {p.nickname && " · " + p.nickname}{" "}
            <small>
              Lv {p.level}
              {p.location === "box" ? " · Box" : ""}
            </small>
          </button>
        ))}
        {!visible.length && <small>No members match this search.</small>}
      </div>
    </div>
  );
}

// Show the inputs behind each effective stat and let the user vary its stage.
function Stats({ mon, info, update, label }) {
  return (
    <div className="match-stats">
      <div>
        <b>Stat</b>
        <span>Base</span>
        <span>IV</span>
        <span>EV</span>
        <span>Now</span>
        <span>Stage</span>
      </div>
      {STAT_FIELDS.map((key, i) => (
        <div key={key}>
          <span>{statNames[i]}</span>
          <span>{info?.base?.[key] ?? "—"}</span>
          <span>{info?.ivs?.[key] ?? "—"}</span>
          <span>{info?.evs?.[key] ?? "—"}</span>
          <b>{info?.effective[key] ?? "—"}</b>
          {i > 0 && (
            <select
              aria-label={label + " " + statNames[i] + " stage"}
              value={mon.stages[key]}
              onChange={(e) =>
                update({
                  ...mon,
                  stages: { ...mon.stages, [key]: Number(e.target.value) },
                })
              }
            >
              {stages.map((n) => (
                <option key={n} value={n}>
                  {n > 0 ? "+" + n : n}
                </option>
              ))}
            </select>
          )}
        </div>
      ))}
    </div>
  );
}

// Show one move's damage range and expandable roll details.
function Move({ move, active, choose }) {
  const [low, high] = move.range_fraction;
  return (
    <div className="match-move">
      <button type="button" aria-pressed={active} onClick={choose}>
        <span>
          <b>{moveLabel(move.name)}</b>
          <small>
            {moveLabel(move.type)} · {move.category}
            {move.priority > 0 ? " · +" + move.priority : ""}
          </small>
        </span>
        <span>
          {!move.power ? (
            moveLabel(move.effect)
          ) : high === 0 ? (
            "Immune"
          ) : (
            <>
              <b>
                {pct(low)} – {pct(high)}
              </b>
              <small>
                {move.rolls[0]}–{move.rolls.at(-1)} HP · {pct(move.ko)} KO
              </small>
            </>
          )}
        </span>
      </button>
      <details>
        <summary>
          {move.pp != null ? move.pp + " PP · " : ""}
          {move.accuracy ? move.accuracy + "% accuracy" : "Always hits"} ·
          Details
        </summary>
        {move.power ? (
          <div>
            <b>Power {move.power} · Normal rolls</b>
            <p>{move.rolls.join(", ")}</p>
            <b>Critical rolls</b>
            <p>{move.critical_rolls.join(", ") || "Critical hits blocked"}</p>
          </div>
        ) : (
          <p>{moveLabel(move.effect)}</p>
        )}
      </details>
    </div>
  );
}

// Combine a combatant's health, moves, stats and team selector on one side.
function Fighter({
  side,
  mon,
  info,
  update,
  members,
  choose,
  selected,
  select,
  metadata,
}) {
  const label = side === "player" ? "Your side" : "Opponent";
  const name = info?.name || displayName({ ...mon, nickname: "" }, metadata);
  return (
    <article className={"fighter " + side} aria-label={label}>
      <div className="fighter-head">
        <div>
          <b className="eyebrow">
            {label} · Lv {mon.level}
          </b>
          <h3>
            {name}
            {mon.nickname && " · " + mon.nickname}
          </h3>
        </div>
        <div>
          {mon.types.map((t) => (
            <span className="match-type" key={t}>
              {moveLabel(t)}
            </span>
          ))}
        </div>
      </div>
      <small>
        {mon.ability ? moveLabel(mon.ability) : "Unknown ability"} ·{" "}
        {mon.held_item ? moveLabel(mon.held_item) : "No item"} ·{" "}
        {moveLabel(mon.status)}
        {info?.nature && " · " + info.nature}
      </small>
      <label className="match-hp">
        HP
        <input
          aria-label={label + " HP"}
          type="number"
          min="1"
          max={mon.stats.hp}
          value={mon.hp}
          onChange={(e) =>
            update({
              ...mon,
              hp: e.target.value === "" ? "" : e.target.valueAsNumber,
            })
          }
        />
        / {mon.stats.hp}
        <progress
          aria-label={label + " health"}
          value={mon.hp || 0}
          max={mon.stats.hp}
        />
      </label>
      <div
        className="match-moves"
        style={{ "--slots": Math.max(1, mon.moves.filter((m) => m.pp).length) }}
      >
        {info?.moves.map((move, i) => (
          <Move
            key={move.name}
            move={move}
            active={i === selected}
            choose={() => select(i)}
          />
        ))}
      </div>
      <Stats mon={mon} info={info} update={update} label={label} />
      <Team
        members={members}
        active={mon}
        choose={choose}
        metadata={metadata}
        side={side}
      />
    </article>
  );
}

// Compare two temporary combatants and pass a valid opening back to the planner.
export default function Matchup({
  players,
  opponents,
  metadata,
  initial,
  selected = [],
  onOpening,
  disabled,
  demo = false,
}) {
  const [player, setPlayer] = useState(initial ?? players[0]);
  const [opponent, setOpponent] = useState(opponents[0]);
  const [left, pickLeft] = useState(0),
    [right, pickRight] = useState(0);

  const { data, error, retry } = usePreview(player, opponent);
  // The API indexes the order matrix by player move first, then opponent move.
  const first = data?.order[left][right];
  const move = data?.player.moves[left];

  const original = players.find((p) => p.id === player.id);
  const rival = opponents.find((p) => p.id === opponent.id);
  // Only the lead and move slot carry over to a battle. Require the original
  // HP and stages so the preview matches the opening we submit.
  const modified = [
    [player, original],
    [opponent, rival],
  ].some(
    ([current, saved]) =>
      current.hp !== saved.hp ||
      Object.keys(current.stages).some(
        (stat) => current.stages[stat] !== saved.stages[stat],
      ),
  );

  const full = selected.length >= 6 && !selected.includes(player.id);
  const reason = modified
    ? "Reset HP and stages to use this opening."
    : opponent.id !== opponents[0].id
      ? "Choose the opposing lead, " +
        displayName(opponents[0], metadata) +
        ", to test an opening."
      : full
        ? "Free a slot in the battle team to use this lead."
        : "";

  return (
    <section className="matchup" aria-label="Matchup planner">
      <div className="match-bar">
        <h2>Matchup planner</h2>
        <button
          className="secondary"
          type="button"
          onClick={() => {
            setPlayer(original);
            setOpponent(rival);
          }}
        >
          Reset HP and stages
        </button>
      </div>
      <p>
        Pick a Pokémon and move on each side. Ranges show normal hits as a share
        of maximum HP. KO chances include misses and critical hits, assuming the
        move gets a turn.
      </p>
      <p className="muted">
        HP and stage edits are temporary and reset when you change that member.
        This preview leaves out switches and trainer decisions.
      </p>
      <Errors error={error} />
      {error && retry && (
        <button type="button" className="secondary" onClick={retry}>
          Retry calculation
        </button>
      )}
      <div className="match-order" role="status">
        {data ? (
          <>
            <b>
              {first === "tie"
                ? "Speed tie · 50% each"
                : data[first].name + " moves first"}
            </b>
            <span>
              {moveLabel(move.name)} vs{" "}
              {moveLabel(data.opponent.moves[right].name)}
            </span>
            <div className="match-mobile">
              {[move, data.opponent.moves[right]].map((m, i) => (
                <span key={i}>
                  {i ? data.opponent.name : data.player.name} ·{" "}
                  {m.power
                    ? m.range_fraction[1] === 0
                      ? "0 damage"
                      : pct(m.ko) + " KO"
                    : moveLabel(m.effect)}
                </span>
              ))}
            </div>
          </>
        ) : error ? (
          "Calculation unavailable"
        ) : (
          "Calculating matchup…"
        )}
      </div>
      <div className="match-pair">
        <Fighter
          side="player"
          mon={player}
          info={data?.player}
          update={setPlayer}
          members={players}
          metadata={metadata}
          choose={(p) => {
            setPlayer(p);
            pickLeft(0);
          }}
          selected={left}
          select={pickLeft}
        />
        <Fighter
          side="opponent"
          mon={opponent}
          info={data?.opponent}
          update={setOpponent}
          members={opponents}
          metadata={metadata}
          choose={(p) => {
            setOpponent(p);
            pickRight(0);
          }}
          selected={right}
          select={pickRight}
        />
      </div>
      <div className="match-bar">
        <span>
          {reason ||
            "The simulation chooses the opponent’s move using trainer AI."}
        </span>
        {move?.kind === "move" && (
          <button
            type="button"
            className="primary"
            disabled={disabled || !!reason}
            onClick={() => onOpening(original, move)}
          >
            {demo ? "Simulate" : "Set opening"} · {data.player.name} with{" "}
            {moveLabel(move.name)}
          </button>
        )}
      </div>
      <Field label="Battle notes · cleared when you leave this matchup">
        <textarea rows="2" placeholder="Plan a switch or note a risky roll…" />
      </Field>
    </section>
  );
}

// Fetch the trainer's full team when the user opens the matchup panel.
export function TrainerMatchup({ trainer, ...props }) {
  const [open, setOpen] = useState(false);
  const [team, setTeam] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!open || team) return;
    let active = true;
    setError(null);
    get("trainers/" + encodeURIComponent(trainer.id))
      .then((t) => {
        if (active) setTeam(t.team);
      })
      .catch((e) => {
        if (active) setError(e);
      });

    return () => {
      active = false;
    };
  }, [open, team, trainer.id]);

  return (
    <details
      className="evidence trainer-match"
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary>
        Matchup planner · Compare party and box against {trainer.name}
      </summary>
      <Errors error={error} />
      {team ? (
        <Matchup {...props} opponents={team} />
      ) : (
        !error && open && <p role="status">Loading opponent…</p>
      )}
    </details>
  );
}
