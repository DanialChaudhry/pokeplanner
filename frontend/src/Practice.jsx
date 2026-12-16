import React, { useEffect, useState } from "react";
import { get, post } from "./api";
import { Errors, Field } from "./components";
import Matchup from "./Matchup";
import { Metrics } from "./Results";
import Replay, { moveLabel } from "./Replay";

// Compare seeded openings and inspect how each plan handles unfavorable rolls.
export default function Practice({ metadata }) {
  const [replay, setReplay] = useState(null);
  const [sortMode, setSortMode] = useState("crits"),
    [options, setOptions] = useState([]),
    [selected, setSelected] = useState(null),
    [rows, setRows] = useState(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(null);

  useEffect(() => {
    get("demos").then(setOptions).catch(setError);
  }, []);

  // Clear the previous replay before loading all openings for a new matchup.
  async function compare(option) {
    setReplay(null);
    setSelected(option);
    setRows(null);
    setBusy(true);
    setError(null);

    try {
      setRows(await post("demos/" + option.id, null));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  // Replace the last custom opening while keeping the built-in comparisons available.
  async function tryPlan(mon, move) {
    setBusy(true);
    setError(null);

    try {
      const [plan] = await post("demos/" + selected.id + "/plan", {
        lead: mon.id,
        move: move.slot,
      });

      setReplay(null);
      setRows([...rows.filter((r) => !r.custom), plan]);
      document.getElementById("openings")?.focus();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="workspace">
      <h1>Compare openings</h1>
      <p>
        These practice teams start at full HP and use a limited set of Platinum
        moves. Your team size comes first. Practice opponents stay in until they
        faint.
      </p>
      {!options.length && !error && (
        <p role="status">Loading practice teams…</p>
      )}
      <div className="practice-grid">
        {options.map((option) => (
          <button
            key={option.id}
            className="secondary"
            aria-pressed={selected === option}
            disabled={busy}
            onClick={() => compare(option)}
          >
            <b>
              {option.size}v{option.foes} · {option.difficulty}
            </b>
          </button>
        ))}
      </div>
      {selected && (
        <>
          <div className="match-bar">
            {busy ? (
              <span role="status">
                {rows ? "Testing your opening…" : "Testing every lead…"}
              </span>
            ) : (
              <a href="#openings">Jump to results and replay ↓</a>
            )}
          </div>
          <Matchup
            key={selected.id}
            players={selected.player}
            opponents={selected.opponent}
            metadata={metadata}
            onOpening={tryPlan}
            disabled={busy || !rows}
            demo
          />
        </>
      )}
      <div id="openings" tabIndex={-1}>
        <Errors error={error} />
        {busy && <p>Simulating each opening with the same trial seeds…</p>}
        {rows && (
          <>
            <h2>
              {selected.size}v{selected.foes} · {selected.difficulty}
            </h2>
            <p>
              All openings use the same {rows[0].trials} seeds and automatic
              follow-up decisions. Small differences may reflect sampling noise.
            </p>
            <Field label="Rank guaranteed deathless lines first">
              <select
                value={sortMode}
                onChange={(e) => setSortMode(e.target.value)}
              >
                <option value="crits">Enemy always crits</option>
                <option value="no-crits">No critical hits</option>
              </select>
            </Field>
            <p>
              Then sorted by simulated wins. Guarantees cover every modeled AI
              move and speed tie at fixed damage rolls, including accuracy
              checks. The percentages below use normal random trials and
              automatic follow-up moves.
            </p>
            <a href="#replay">View turn-by-turn replay ↓</a>
            {[...rows]
              .sort(
                (a, b) =>
                  Number(b.guarantees[sortMode]) -
                    Number(a.guarantees[sortMode]) ||
                  b.win_probability - a.win_probability ||
                  b.deathless_win_probability - a.deathless_win_probability,
              )
              .map((row) => (
                <div key={row.move}>
                  <h3>
                    {row.move.includes(" ") ? row.move : moveLabel(row.move)}
                  </h3>
                  <b className={row.guarantees[sortMode] ? "proof" : "muted"}>
                    {row.guarantees[sortMode]
                      ? "Guaranteed deathless under selected rolls"
                      : "No deathless guarantee found"}
                  </b>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => {
                      setReplay({ id: row.analysis_id, mode: sortMode });
                      requestAnimationFrame(() =>
                        document.getElementById("replay")?.scrollIntoView(),
                      );
                    }}
                  >
                    View line ·{" "}
                    {row.move.includes(" ") ? row.move : moveLabel(row.move)}
                  </button>
                  <Metrics result={row} />
                </div>
              ))}
            <div id="replay">
              <Replay
                key={rows.at(-1).analysis_id + JSON.stringify(replay)}
                rows={rows}
                initial={replay}
              />
            </div>
          </>
        )}
      </div>
    </section>
  );
}
