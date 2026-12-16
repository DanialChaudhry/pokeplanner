import React, { useState } from "react";
import { get } from "./api";
import { Field, Empty, Evidence } from "./components";
import PokemonForm from "./PokemonForm";
import { blankPokemon, displayName } from "./model";

// Edit roster and ruleset details and inspect previously saved revisions.
export default function RunDesk({
  run,
  setRun,
  metadata,
  save,
  busy,
  savedRevision,
  conflict,
  onReload,
  onRebase,
}) {
  const [edit, setEdit] = useState(null),
    [filter, setFilter] = useState("all"),
    [history, setHistory] = useState(null),
    [historyError, setHistoryError] = useState("");

  // Apply a member edit to its original roster slot or append a new member.
  function apply(p) {
    const copy = [...run.roster];
    if (edit.index < 0) copy.push(p);
    else copy[edit.index] = p;
    setRun({ ...run, roster: copy });
    setEdit(null);
  }

  // Load the saved revision summaries on demand without replacing the working copy.
  async function revisions() {
    try {
      setHistory(await get(`runs/${encodeURIComponent(run.id)}/revisions`));
    } catch (e) {
      setHistoryError(e.message);
    }
  }

  return (
    <section className="workspace">
      <div className="section-head">
        <div>
          <p className="eyebrow">
            RUN / {savedRevision ? `REVISION ${savedRevision}` : "UNSAVED"}
          </p>
          <h1>Roster desk</h1>
        </div>
        <button
          className="primary"
          disabled={busy || !!edit || !run.roster.length}
          onClick={save}
        >
          Save run
        </button>
      </div>
      {conflict && (
        <div className="notice" role="alert">
          <h3>Another revision was saved</h3>
          <p>
            Your edits are retained. Latest revision: {conflict.revision}.
            Choose how to recover.
          </p>
          <div className="actions">
            <button className="secondary" onClick={onReload}>
              Load latest snapshot
            </button>
            <button className="secondary" onClick={onRebase}>
              Keep my edits on latest revision
            </button>
          </div>
          <p>
            Keeping edits replaces the latest roster on your next save. Existing
            deaths are preserved. Review the comparison first.
          </p>
          <Evidence
            title="Compare latest snapshot with my unsaved edits"
            data={{ latest: conflict, my_edits: run }}
          />
        </div>
      )}
      <div className="panel form-grid">
        <Field
          label="Run ID"
          hint="Letters, numbers, dots, underscores, colons or hyphens."
        >
          <input
            required
            pattern="[A-Za-z0-9_.:-]+"
            maxLength={80}
            value={run.id}
            disabled={savedRevision > 0}
            onChange={(e) => setRun({ ...run, id: e.target.value })}
          />
        </Field>
        <Field label="Level cap">
          <input
            type="number"
            min={1}
            max={100}
            value={run.level_cap}
            onChange={(e) => setRun({ ...run, level_cap: +e.target.value })}
          />
        </Field>
        <Field label="Ruleset">
          <input readOnly value={run.ruleset} />
        </Field>
        <label className="check">
          <input
            type="checkbox"
            checked={run.duplicate_clause}
            onChange={(event) =>
              setRun({ ...run, duplicate_clause: event.target.checked })
            }
          />
          Reroll species already caught in this run
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={run.reviewed}
            onChange={(e) => setRun({ ...run, reviewed: e.target.checked })}
          />
          I have reviewed HP, PP and living/dead status
        </label>
      </div>
      <div className="toolbar">
        <div className="segments" aria-label="Roster location filter">
          {["all", "party", "box", "dead"].map((x) => (
            <button
              key={x}
              aria-pressed={filter === x}
              onClick={() => setFilter(x)}
            >
              {x}{" "}
              {x === "all"
                ? run.roster.length
                : run.roster.filter((p) => p.location === x).length}
            </button>
          ))}
        </div>
        <button
          className="secondary"
          onClick={() => setEdit({ index: -1, pokemon: blankPokemon() })}
        >
          Add member
        </button>
      </div>
      {edit && (
        <PokemonForm
          key={edit.pokemon.id}
          initial={edit.pokemon}
          title={edit.index < 0 ? "Add roster member" : "Edit roster member"}
          metadata={metadata}
          deadLocked={savedRevision > 0 && edit.pokemon.location === "dead"}
          onSave={apply}
          onCancel={() => setEdit(null)}
        />
      )}
      <div className="cards">
        {run.roster.map(
          (p, i) =>
            (filter === "all" || p.location === filter) && (
              <article
                className={`pokemon ${p.location === "dead" ? "dead" : ""}`}
                key={p.id}
              >
                <div className="avatar" aria-hidden="true">
                  {displayName(p, metadata)[0]}
                </div>
                <div className="member-content">
                  <h3>{displayName(p, metadata)}</h3>
                  <p>
                    Lv {p.level} · {p.types.join(" / ")}
                  </p>
                  <span className="pill">
                    {p.location} · HP {p.hp}/{p.stats.hp}
                  </span>
                  <small>
                    {p.moves.map((m) => `${m.move} (${m.pp} PP)`).join(" · ")}
                  </small>
                  <div className="actions">
                    <button
                      className="quiet"
                      onClick={() => setEdit({ index: i, pokemon: p })}
                      aria-label={`Edit ${displayName(p, metadata)}`}
                    >
                      Edit
                    </button>
                    {!(savedRevision > 0 && p.location === "dead") && (
                      <button
                        className="quiet"
                        onClick={() =>
                          setRun({
                            ...run,
                            roster: run.roster.filter((_, j) => j !== i),
                          })
                        }
                        aria-label={`Remove ${displayName(p, metadata)}`}
                      >
                        Remove
                      </button>
                    )}
                  </div>
                </div>
              </article>
            ),
        )}
      </div>
      {!run.roster.length && (
        <Empty title="Build your roster">
          Add your first member with observed stats, moves and current
          resources.
        </Empty>
      )}
      <div className="panel form-grid">
        <Field label="Consumed encounters (one per line)">
          <textarea
            rows={4}
            value={run.consumed_encounters.join("\n")}
            onChange={(e) =>
              setRun({
                ...run,
                consumed_encounters: e.target.value.split("\n"),
              })
            }
          />
        </Field>
        <Field label="Completed trainer IDs (one per line)">
          <textarea
            rows={4}
            value={run.completed_trainers.join("\n")}
            onChange={(e) =>
              setRun({ ...run, completed_trainers: e.target.value.split("\n") })
            }
          />
        </Field>
      </div>
      {savedRevision > 0 && (
        <div className="panel">
          <button className="secondary" onClick={revisions}>
            Load revision history
          </button>
          {historyError && <p role="alert">{historyError}</p>}
          {history?.items.map((row) => (
            <details key={row.revision}>
              <summary>
                Revision {row.revision} ·{" "}
                {new Date(row.saved_at).toLocaleString()}
              </summary>
              <HistorySnapshot runId={run.id} revision={row.revision} />
            </details>
          ))}
        </div>
      )}
    </section>
  );
}

// Fetch the historical roster only when the user asks to inspect its contents.
function HistorySnapshot({ runId, revision }) {
  const [data, setData] = useState(null),
    [error, setError] = useState("");

  return (
    <div>
      <button
        className="quiet"
        onClick={() =>
          get(`runs/${encodeURIComponent(runId)}/revisions/${revision}`)
            .then(setData)
            .catch((e) => setError(e.message))
        }
      >
        Inspect immutable snapshot
      </button>
      {error && <p role="alert">{error}</p>}
      {data && <Evidence title="Historical roster and rules" data={data} />}
    </div>
  );
}
