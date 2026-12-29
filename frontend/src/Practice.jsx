import React, { useEffect, useState } from "react";
import { get, post } from "./api";
import { displayName } from "./model";
import { Errors } from "./components";
import Matchup from "./Matchup";
import OpeningTable from "./OpeningTable";

// Compare seeded openings and inspect how each plan handles unfavorable rolls.
export default function Practice({ metadata }) {
  const [options, setOptions] = useState([]),
    [selected, setSelected] = useState(null),
    [rows, setRows] = useState(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(null);

  useEffect(() => {
    // Dashboard links select a team without storing any run data in the URL.
    let active = true;
    const team = new URLSearchParams(location.search).get("team");
    get("demos")
      .then((data) => {
        if (!active) return;
        setOptions(data);
        const match = data.find((option) => String(option.id) === team);
        if (match) compare(match);
      })
      .catch((error) => {
        if (active) setError(error);
      });
    return () => {
      active = false;
    };
  }, []);

  // Clear the previous replay before loading all openings for a new matchup.
  async function compare(option) {
    history.replaceState(null, "", "?team=" + encodeURIComponent(option.id));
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
      <div className="desk-title">
        <div>
          <p className="muted">Platinum singles / Practice battle</p>
          <h1>Battle planner</h1>
        </div>
        <label>
          Matchup{" "}
          <select
            disabled={busy || !options.length}
            value={selected?.id ?? ""}
            onChange={(e) =>
              compare(options.find((t) => String(t.id) === e.target.value))
            }
          >
            <option value="" disabled>
              {options.length ? "Choose teams" : "Loading…"}
            </option>
            {options.map((t) => (
              <option key={t.id} value={t.id}>
                {t.size}v{t.foes} · {t.difficulty} ·{" "}
                {displayName(t.player[0], metadata)} vs{" "}
                {displayName(t.opponent[0], metadata)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p className="muted">
        Full HP · Limited Platinum moves · Opponents stay in until they faint.
      </p>
      {!selected &&
        options.map((t) => (
          <button className="fixture" key={t.id} onClick={() => compare(t)}>
            <b>
              {t.size}v{t.foes}
            </b>
            <span>
              {displayName(t.player[0], metadata)} vs{" "}
              {displayName(t.opponent[0], metadata)}
            </span>
            <small>{t.difficulty}</small>
          </button>
        ))}
      {selected && (
        <>
          <div className="match-bar">
            {busy ? (
              <span role="status">
                {rows ? "Testing your opening…" : "Testing every lead…"}
              </span>
            ) : (
              <a href="#openings">
                {rows ? "Full-HP results ↓" : "See error ↓"}
              </a>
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
        {rows?.length > 0 && (
          <OpeningTable key={rows.at(-1).analysis_id} rows={rows} />
        )}
      </div>
    </section>
  );
}
