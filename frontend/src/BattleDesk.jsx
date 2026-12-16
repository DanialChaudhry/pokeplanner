import React, { useState } from "react";
import { get, post } from "./api";
import { Field, Errors, Evidence, Empty } from "./components";
import { TrainerPicker, BudgetFields } from "./AnalysisControls";
import { SimulationResult, TeamResult } from "./Results";
import { displayName, living, pct } from "./model";
import { TrainerMatchup } from "./Matchup";
import Replay from "./Replay";
import { useSimulationJob } from "./useSimulationJob";

// Assemble a battle team, choose an opening and compare the API's forecasts.
export default function BattleDesk({ run, metadata, dirty }) {
  const [trainer, setTrainer] = useState(null),
    [selected, setSelected] = useState(() =>
      living(run)
        .filter((p) => p.location === "party")
        .slice(0, 6)
        .map((p) => p.id),
    ),
    [opening, setOpening] = useState(""),
    [lead, setLead] = useState(""),
    [budget, setBudget] = useState({
      trials: 256,
      seed: 42,
      max_seconds: 15,
      max_turns: 200,
    }),
    [searchBudget, setSearchBudget] = useState({
      trials: 32,
      seed: 42,
      max_seconds: 30,
      team_size: 3,
      max_candidates: 8,
    }),
    [error, setError] = useState(null),
    [busy, setBusy] = useState(false),
    [result, setResult] = useState(null),
    [actions, setActions] = useState(null),
    [score, setScore] = useState(null),
    [teams, setTeams] = useState(null),
    [actionRoster, setActionRoster] = useState([]),
    [recordId, setRecordId] = useState(""),
    [record, setRecord] = useState(null);

  const pool = living(run);
  const simulation = useSimulationJob(run.id, setResult);
  const chosen = selected
    .map((id) => pool.find((p) => p.id === id))
    .filter(Boolean);

  // The engine starts with slot zero. Move the lead there while preserving
  // the relative order of the bench.
  const player = lead
    ? [
        ...chosen.filter((p) => p.id === lead),
        ...chosen.filter((p) => p.id !== lead),
      ]
    : chosen;

  // Share loading and error handling across requests that return results directly.
  async function perform(fn) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  // Use the same team order and trainer for scoring and simulation.
  function request() {
    return { player, trainer_id: trainer.id };
  }

  const disabled =
    busy ||
    simulation.running ||
    dirty ||
    !run.reviewed ||
    !trainer ||
    !trainer.supported ||
    !player.length;

  return (
    <section className="workspace">
      <div className="section-head">
        <div>
          <p className="eyebrow">BATTLE / {run.id}</p>
          <h1>Choose your opening.</h1>
        </div>
      </div>
      <Errors error={error} />
      {!run.reviewed && (
        <p className="notice">
          Confirm HP, PP and living status on the roster before analysis.
        </p>
      )}
      {dirty && (
        <p className="notice">
          Save your current roster before running an analysis.
        </p>
      )}
      <TrainerPicker
        value={trainer}
        onChange={(t) => {
          setTrainer(t);
          setResult(null);
          setActions(null);
          setTeams(null);
          setScore(null);
        }}
      />
      {trainer && pool.length > 0 && (
        <TrainerMatchup
          key={trainer.id}
          trainer={trainer}
          players={pool}
          initial={player[0]}
          metadata={metadata}
          selected={selected}
          disabled={
            dirty ||
            !run.reviewed ||
            busy ||
            simulation.running ||
            !trainer.supported
          }
          onOpening={(mon, move) => {
            if (!selected.includes(mon.id)) setSelected([...selected, mon.id]);
            setLead(mon.id);
            setOpening(JSON.stringify({ kind: "move", slot: move.slot }));
            setResult(null);
            setActions(null);
            setTeams(null);
            setScore(null);
            document.getElementById("battle-team").focus();
          }}
        />
      )}
      <form
        className="panel"
        onSubmit={(e) => {
          e.preventDefault();
          setResult(null);
          simulation.start({
            ...request(),
            budget,
            opening: opening ? JSON.parse(opening) : null,
          });
        }}
      >
        <h2 tabIndex={-1} id="battle-team">
          Battle team & lead
        </h2>
        <p className="muted">
          Only living members under the level cap are selectable. Team order
          sets the lead and replacement order.
        </p>
        <div className="team-options">
          {pool.map((p) => (
            <label className="check" key={p.id}>
              <input
                type="checkbox"
                checked={selected.includes(p.id)}
                disabled={!selected.includes(p.id) && selected.length >= 6}
                onChange={(e) => {
                  setOpening("");
                  setSelected(
                    e.target.checked
                      ? [...selected, p.id]
                      : selected.filter((id) => id !== p.id),
                  );
                  if (lead === p.id && !e.target.checked) setLead("");
                }}
              />
              {displayName(p, metadata)} · Lv {p.level} · HP {p.hp}/{p.stats.hp}
            </label>
          ))}
        </div>
        {!pool.length && (
          <Empty title="No eligible members">
            Review living status, HP and the level cap in your roster.
          </Empty>
        )}
        <Field label="Lead">
          <select
            value={lead || player[0]?.id || ""}
            onChange={(e) => {
              setOpening("");
              setLead(e.target.value);
            }}
          >
            <option value="">Choose a lead</option>
            {chosen.map((p) => (
              <option key={p.id} value={p.id}>
                {displayName(p, metadata)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Opening move or switch">
          <select value={opening} onChange={(e) => setOpening(e.target.value)}>
            <option value="">Automatic · survival policy</option>
            {player[0]?.moves.map((m, slot) => (
              <option
                key={m.move}
                disabled={!m.pp}
                value={JSON.stringify({ kind: "move", slot })}
              >
                {m.move} · {m.pp} PP
              </option>
            ))}
            {player.map(
              (p, slot) =>
                slot > 0 && (
                  <option
                    key={p.id}
                    value={JSON.stringify({ kind: "switch", slot })}
                  >
                    Switch to {displayName(p, metadata)}
                  </option>
                ),
            )}
          </select>
        </Field>
        <BudgetFields budget={budget} onChange={setBudget} />
        <div className="actions">
          <button className="primary" disabled={disabled}>
            Simulate battle
          </button>
          <button
            type="button"
            className="secondary"
            disabled={disabled}
            onClick={() =>
              perform(async () => {
                setActions(await post("player-actions/recommend", request()));
                setActionRoster(player);
              })
            }
          >
            Rank opening actions
          </button>
          <button
            type="button"
            className="quiet"
            disabled={disabled}
            onClick={() =>
              perform(async () =>
                setScore(await post("trainer-actions/score", request())),
              )
            }
          >
            Inspect trainer AI
          </button>
        </div>
        <p className="muted">
          Simulation progress counts trials. Cancellation takes effect between
          bounded trials. Team planning below is synchronous.
        </p>
      </form>
      <Errors error={simulation.error} />
      {simulation.error && simulation.job && (
        <button className="secondary" onClick={simulation.retry}>
          Retry job status
        </button>
      )}
      {simulation.job && (
        <div className="panel" role="status">
          <h2>Simulation {simulation.job.status}</h2>
          {simulation.job.progress && (
            <>
              <p>
                {simulation.job.progress.completed} /{" "}
                {simulation.job.progress.total} trials completed
              </p>
              <progress
                aria-label="Simulation trial progress"
                max={simulation.job.progress.total}
                value={simulation.job.progress.completed}
              />
            </>
          )}
          {simulation.running && (
            <p className="muted">
              You can return to this run while trials are in progress.
            </p>
          )}
          {simulation.running && (
            <button
              className="secondary"
              onClick={simulation.cancel}
              disabled={simulation.job.status === "cancelling"}
            >
              Cancel simulation
            </button>
          )}
          <Errors
            error={
              simulation.job.problems?.length
                ? { problems: simulation.job.problems }
                : null
            }
          />
          {result && <a href="#battle-result">View battle result ↓</a>}
          {simulation.job.status === "cancelled" && (
            <p>No partial probabilities were saved.</p>
          )}
        </div>
      )}
      {busy && (
        <div className="notice" role="status">
          Analysis is running. Results will appear when the server finishes.
        </div>
      )}
      {actions && (
        <div className="panel">
          <h2>Ranked opening actions</h2>
          <p className="muted">
            Lowest faint risk first, then knockout chance and damage. These
            estimates use current stats and move order. They omit recoil and
            setup effects.
          </p>
          <div
            className="table-scroll"
            tabIndex={0}
            role="region"
            aria-label="Action comparison"
          >
            <table>
              <thead>
                <tr>
                  <th>Action</th>
                  <th>Faint risk</th>
                  <th>Expected incoming</th>
                  <th>Expected damage</th>
                  <th>Immediate KO</th>
                </tr>
              </thead>
              <tbody>
                {actions.actions.map((row, i) => (
                  <tr key={i}>
                    <th>
                      {row.action.kind === "move"
                        ? actionRoster[0]?.moves[row.action.slot]?.move
                        : row.action.kind === "switch"
                          ? `Switch to ${displayName(actionRoster[row.action.slot], metadata)}`
                          : "Struggle"}
                    </th>
                    <td data-label="Faint risk">{pct(row.faint_risk)}</td>
                    <td data-label="Incoming damage">
                      {row.expected_incoming.toFixed(2)}
                    </td>
                    <td data-label="Damage dealt">
                      {row.expected_damage.toFixed(2)}
                    </td>
                    <td data-label="Immediate KO">
                      {pct(row.immediate_ko_probability)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Evidence data={actions} />
        </div>
      )}
      {score && (
        <div className="panel">
          <h2>Trainer scoring trace</h2>
          <Evidence
            title="Source-derived scores, ties & randomized selection"
            data={score}
          />
        </div>
      )}
      {result && (
        <div id="battle-result" tabIndex={-1} className="results">
          <h2>Battle result</h2>
          <p className="muted">
            Against {result.trainer.name} ·{" "}
            {result.roster.map((p) => displayName(p, metadata)).join(" · ")}
          </p>

          <SimulationResult
            result={result}
            roster={result.roster}
            metadata={metadata}
          />
          <Replay key={result.analysis_id} rows={[result]} />
        </div>
      )}
      <form
        className="panel"
        onSubmit={(e) => {
          e.preventDefault();
          perform(async () =>
            setTeams(
              await post("teams/recommend", {
                run_id: run.id,
                trainer_id: trainer.id,
                budget: searchBudget,
              }),
            ),
          );
        }}
      >
        <h2>Compare teams from the whole roster</h2>
        <p className="muted">
          The server searches living, supported members and uses the saved run.
        </p>
        <BudgetFields search budget={searchBudget} onChange={setSearchBudget} />
        <button
          className="primary"
          disabled={busy || dirty || !run.reviewed || !trainer?.supported}
        >
          Recommend teams
        </button>
      </form>
      {teams && (
        <TeamResult result={teams} roster={run.roster} metadata={metadata} />
      )}
      <form
        className="panel"
        onSubmit={(e) => {
          e.preventDefault();
          perform(async () =>
            setRecord(await get(`analyses/${encodeURIComponent(recordId)}`)),
          );
        }}
      >
        <h2>Reopen a persisted analysis</h2>
        <Field label="Analysis ID">
          <input
            required
            value={recordId}
            onChange={(e) => setRecordId(e.target.value)}
          />
        </Field>
        <button className="secondary" disabled={busy}>
          Load analysis
        </button>
        {record?.kind === "simulation" && (
          <Replay
            key={record.id}
            rows={[{ ...record.result, analysis_id: record.id }]}
          />
        )}
        {record && (
          <Evidence
            title="Stored input, result & reproducibility metadata"
            data={record}
          />
        )}
      </form>
    </section>
  );
}
