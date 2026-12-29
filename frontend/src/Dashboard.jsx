import React, { useEffect, useState } from "react";
import { get } from "./api";
import { displayName, cleanLines } from "./model";
import { moveLabel } from "./Replay";

// A read-only summary of the active draft, including unsaved roster changes.
function Party({ run, metadata, navigate, dirty }) {
  const party = run.roster.filter((p) => p.location === "party");
  const count = (location) =>
    run.roster.filter((p) => p.location === location).length;
  return (
    <>
      <div className="desk-title">
        <h1>{run.id || "New run"}</h1>
        <span>{dirty ? "Unsaved changes" : "Revision " + run.revision}</span>
      </div>
      <div className="tally">
        Level cap {run.level_cap} · {cleanLines(run.completed_trainers).length}{" "}
        trainers beaten · {cleanLines(run.consumed_encounters).length}{" "}
        encounters
      </div>
      <div className="desk-title">
        <h2>Party · {party.length}/6</h2>
        <button className="text-action" onClick={() => navigate("roster")}>
          Edit roster
        </button>
      </div>
      {party.map((p, i) => (
        <div className="member" key={p.id}>
          <span className="slot-number">{String(i + 1).padStart(2, "0")}</span>
          <div>
            <b>{displayName(p, metadata)}</b> · Lv {p.level}
            <div className="muted">
              {p.moves.map((m) => moveLabel(m.move)).join(" / ")}
            </div>
          </div>
          <div className="health">
            {p.hp} / {p.stats.hp} HP
            <progress
              aria-label={displayName(p, metadata) + " health"}
              value={p.hp}
              max={p.stats.hp}
            />
          </div>
        </div>
      ))}
      {!party.length && <p>Add a Pokémon to your party in the roster.</p>}
      <div className="tally">
        {count("box")} boxed · {count("dead")} dead
      </div>
      <div className="actions">
        <button className="primary" onClick={() => navigate("battle")}>
          Choose opponent →
        </button>
        <button className="secondary" onClick={() => navigate("planning")}>
          Plan upcoming battles
        </button>
      </div>
    </>
  );
}

// Once a run is open, its party takes the place of the introduction.
function Introduction({ newRun, navigate, busy }) {
  return (
    <div className="run-intro">
      <p className="muted">Pokémon Platinum · Nuzlocke planner</p>
      <h1>
        Plan your run,
        <br />
        <span>battle by battle.</span>
      </h1>
      <p>
        Track your party and encounters, compare opening moves, and see how a
        loss could change your next battle.
      </p>
      <div className="actions">
        <button className="primary" disabled={busy} onClick={newRun}>
          Create a run
        </button>
        <button className="secondary" onClick={() => navigate("import")}>
          Import a save
        </button>
        <a className="text-action" href="#practice-battles">
          Try a demo
        </a>
      </div>
    </div>
  );
}

// Use the actual demo catalog so names and levels stay in sync with the simulator.
export default function Dashboard({
  run,
  metadata,
  navigate,
  dirty,
  newRun,
  busy,
  children,
}) {
  const [teams, setTeams] = useState(null);
  useEffect(() => {
    let active = true;
    get("demos")
      .then((data) => {
        if (active) setTeams(data);
      })
      .catch(() => {
        if (active) setTeams([]);
      });
    return () => {
      active = false;
    };
  }, []);
  return (
    <section className="workspace desk">
      <div>
        {run ? (
          <Party {...{ run, metadata, navigate, dirty }} />
        ) : (
          <Introduction {...{ newRun, navigate, busy }} />
        )}
        <div className="desk-title saved">
          <h2>Saved runs</h2>
          {run ? (
            <button className="text-action" onClick={() => navigate("import")}>
              Import save
            </button>
          ) : (
            <span>Saved locally</span>
          )}
        </div>
        {children}
        <details className="help">
          <summary>Supported mechanics</summary>Selected Platinum singles only.
          Unsupported mechanics stop analysis. Estimates depend on the trainer
          model and the available moves.
        </details>
      </div>
      <aside id="practice-battles" tabIndex={-1}>
        <div className="desk-title">
          <h2>Practice battles</h2>
          <span>Full HP</span>
        </div>
        <p className="muted">
          Choose a matchup to compare leads. No save required.
        </p>
        {!teams && <p role="status">Loading teams…</p>}
        {teams?.length === 0 && (
          <button className="secondary" onClick={() => navigate("practice")}>
            Open demos
          </button>
        )}
        {teams?.map((t) => (
          <button
            className="fixture"
            key={t.id}
            onClick={() => navigate("practice", t.id)}
          >
            <b>
              {t.size}v{t.foes}
            </b>
            <span>
              {t.leads[0]} <small>vs</small> {t.leads[1]}
            </span>
            <small>{t.difficulty}</small>
          </button>
        ))}
      </aside>
    </section>
  );
}
