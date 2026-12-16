import React, { useState } from "react";
import { post } from "./api";
import { TrainerPicker, BudgetFields } from "./AnalysisControls";
import { Field, Errors, Empty, Evidence } from "./components";
import PokemonForm from "./PokemonForm";
import { TeamResult } from "./Results";
import { blankPokemon, displayName, living, pct } from "./model";

// Compare future battles, hypothetical losses and potential captures for a saved run.
export default function Planning({ run, metadata, dirty }) {
  const [mode, setMode] = useState("campaign"),
    [trainer, setTrainer] = useState(null),
    [horizon, setHorizon] = useState([]),
    [consecutive, setConsecutive] = useState(false),
    [loss, setLoss] = useState(""),
    [budget, setBudget] = useState({
      trials: 32,
      seed: 42,
      max_seconds: 30,
      team_size: 3,
      max_candidates: 8,
    }),
    [routes, setRoutes] = useState([]),
    [edit, setEdit] = useState(null),
    [duplicate, setDuplicate] = useState(run.duplicate_clause),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(null),
    [result, setResult] = useState(null),
    [resultMode, setResultMode] = useState("");

  // Update one route while keeping the other draft encounter tables intact.
  function updateRoute(i, changes) {
    setRoutes(routes.map((r, j) => (j === i ? { ...r, ...changes } : r)));
  }

  // Submit the selected analysis and remember which view should render its response.
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setResult(null);
    setError(null);

    try {
      let payload = { run_id: run.id, budget };
      let endpoint;
      if (mode === "campaign") {
        payload.trainer_ids = horizon.map((t) => t.id);
        payload.consecutive = consecutive;
        endpoint = "campaigns/analyze";
      } else if (mode === "counterfactual") {
        payload = { ...payload, trainer_id: trainer.id, pokemon_id: loss };
        endpoint = "counterfactuals/analyze";
      } else {
        payload = {
          ...payload,
          trainer_id: trainer.id,
          routes,
          duplicate_clause: duplicate,
        };
        endpoint = "encounters/evaluate";
      }

      const data = await post(endpoint, payload);
      setResult(data);
      setResultMode(mode);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  // Planning requests send a run ID. Unsaved edits would leave the server
  // analyzing a different roster from the one on screen.
  const canSubmit =
    run.reviewed &&
    !edit &&
    !dirty &&
    !busy &&
    (mode === "campaign"
      ? horizon.length > 0
      : trainer?.supported &&
        (mode === "counterfactual"
          ? !!loss
          : routes.length > 0 && routes.every((r) => r.slots.length > 0)));

  return (
    <section className="workspace">
      <div className="section-head">
        <div>
          <p className="eyebrow">PLANNING / CONDITIONAL ESTIMATES</p>
          <h1>See beyond one fight.</h1>
        </div>
      </div>
      <Errors error={error} />
      {!run.reviewed && (
        <p className="notice">
          Confirm HP, PP and living status on the roster, then save before
          planning.
        </p>
      )}
      {dirty && <p className="notice">Save the roster before planning.</p>}
      <div className="segments">
        {["campaign", "counterfactual", "encounters"].map((x) => (
          <button
            key={x}
            aria-pressed={mode === x}
            onClick={() => {
              setMode(x);
              setResult(null);
              setEdit(null);
              setError(null);
            }}
          >
            {x}
          </button>
        ))}
      </div>
      <p className="lede">
        {mode === "campaign"
          ? "Choose up to five opponents in battle order. Add one twice to practice a rematch."
          : mode === "counterfactual"
            ? "Compare the available roster with the loss of a currently living member."
            : "Evaluate supplied encounter candidates, conditional on successful capture with the stats and moves you enter."}
      </p>
      <TrainerPicker value={trainer} onChange={setTrainer} />
      {mode === "campaign" && (
        <div className="panel">
          <h2>Battle horizon</h2>
          <button
            className="secondary"
            disabled={!trainer?.supported || horizon.length >= 5}
            onClick={() => setHorizon([...horizon, trainer])}
          >
            Add selected trainer to horizon
          </button>
          {horizon.map((t, i) => (
            <div className="horizon-row" key={i}>
              <span>
                {i + 1}. {t.name}
              </span>
              <button
                className="quiet"
                onClick={() => setHorizon(horizon.filter((_, j) => i !== j))}
                aria-label={`Remove ${t.name} from horizon`}
              >
                Remove
              </button>
            </div>
          ))}
          {!horizon.length && (
            <Empty title="No battles selected">
              Select a trainer and add them to the horizon.
            </Empty>
          )}
          <label className="check">
            <input
              type="checkbox"
              checked={consecutive}
              onChange={(e) => {
                setConsecutive(e.target.checked);
                setResult(null);
              }}
            />
            Carry HP, PP and losses between fights
          </label>
          <p className="muted">
            {consecutive
              ? "Use the eligible party in roster order. Each survivor keeps its remaining health and moves. A wipe ends the trial."
              : "Compare teams for each opponent independently with the full starting roster."}
          </p>
        </div>
      )}
      {mode === "counterfactual" && (
        <div className="panel">
          <Field label="Living member to remove">
            <select value={loss} onChange={(e) => setLoss(e.target.value)}>
              <option value="">Choose member</option>
              {living(run).map((p) => (
                <option key={p.id} value={p.id}>
                  {displayName(p, metadata)}
                </option>
              ))}
            </select>
          </Field>
          <p className="muted">
            Dead members cannot be resurrected by this analysis.
          </p>
        </div>
      )}
      {mode === "encounters" && (
        <>
          <div className="panel">
            <h2>Remaining routes</h2>
            <p className="muted">
              Route availability, encounter probabilities, levels, stats and
              moves are your inputs. This catalog does not contain encounter
              tables.
            </p>
            <label className="check">
              <input
                type="checkbox"
                checked={duplicate}
                onChange={(e) => setDuplicate(e.target.checked)}
              />
              Species-only duplicate rerolls
            </label>
            <button
              className="secondary"
              disabled={routes.length >= 5}
              onClick={() =>
                setRoutes([
                  ...routes,
                  { id: "", method: "", time: "", slots: [] },
                ])
              }
            >
              Add route
            </button>
          </div>
          {routes.map((r, i) => (
            <div className="panel" key={i}>
              <div className="section-head">
                <h3>Route {i + 1}</h3>
                <button
                  className="quiet"
                  onClick={() => setRoutes(routes.filter((_, j) => i !== j))}
                >
                  Remove route {i + 1}
                </button>
              </div>
              <div className="form-grid">
                <Field label={`Route ID ${i + 1}`}>
                  <input
                    value={r.id}
                    onChange={(e) => updateRoute(i, { id: e.target.value })}
                  />
                </Field>
                <Field label={`Method ${i + 1}`}>
                  <input
                    value={r.method}
                    placeholder="e.g. walking"
                    onChange={(e) => updateRoute(i, { method: e.target.value })}
                  />
                </Field>
                <Field label={`Time ${i + 1}`}>
                  <input
                    value={r.time}
                    placeholder="e.g. day"
                    onChange={(e) => updateRoute(i, { time: e.target.value })}
                  />
                </Field>
              </div>
              {r.slots.map((s, j) => (
                <div className="slot" key={j}>
                  <b>{displayName(s.pokemon, metadata)}</b>
                  <Field label={`Probability route ${i + 1} slot ${j + 1}`}>
                    <input
                      type="number"
                      min={0.000001}
                      max={1}
                      step="any"
                      value={s.probability}
                      onChange={(e) =>
                        updateRoute(i, {
                          slots: r.slots.map((x, k) =>
                            j === k
                              ? { ...x, probability: +e.target.value }
                              : x,
                          ),
                        })
                      }
                    />
                  </Field>
                  <button
                    className="quiet"
                    onClick={() =>
                      setEdit({ route: i, index: j, pokemon: s.pokemon })
                    }
                  >
                    Edit candidate {j + 1}
                  </button>
                  <button
                    className="quiet"
                    onClick={() =>
                      updateRoute(i, {
                        slots: r.slots.filter((_, k) => j !== k),
                      })
                    }
                  >
                    Remove candidate {j + 1}
                  </button>
                </div>
              ))}
              <p className="muted">
                Probability total:{" "}
                {r.slots.reduce((sum, s) => sum + s.probability, 0).toFixed(4)}{" "}
                (must equal 1)
              </p>
              <button
                className="secondary"
                disabled={
                  routes.reduce((sum, r) => sum + r.slots.length, 0) >= 20
                }
                onClick={() =>
                  setEdit({
                    route: i,
                    index: -1,
                    pokemon: { ...blankPokemon(), location: "box" },
                  })
                }
              >
                Add encounter candidate
              </button>
              {edit?.route === i && (
                <PokemonForm
                  key={`${i}-${edit.index}`}
                  initial={edit.pokemon}
                  metadata={metadata}
                  title="Encounter candidate"
                  onCancel={() => setEdit(null)}
                  onSave={(pokemon) => {
                    const slots = [...r.slots];
                    if (edit.index < 0) slots.push({ pokemon, probability: 1 });
                    else slots[edit.index] = { ...slots[edit.index], pokemon };
                    updateRoute(i, { slots });
                    setEdit(null);
                  }}
                />
              )}
            </div>
          ))}
        </>
      )}
      <form className="panel" onSubmit={submit}>
        <BudgetFields
          search
          fixedParty={mode === "campaign" && consecutive}
          budget={budget}
          onChange={setBudget}
        />
        <button className="primary" disabled={!canSubmit}>
          {busy ? "Analyzing…" : `Analyze ${mode}`}
        </button>
        <p className="muted">
          This analysis uses the saved run. It is bounded by the total time
          budget.
        </p>
      </form>
      {busy && <p role="status">Planning analysis is running…</p>}
      {result && (
        <div className="results">
          <h2>
            {resultMode === "campaign"
              ? result.mode === "consecutive"
                ? "Consecutive battle results"
                : "Conditional battle horizon"
              : resultMode === "counterfactual"
                ? "Loss counterfactual"
                : "Conditional encounter value"}
          </h2>
          {result.mode === "consecutive" && (
            <div className="panel">
              <h3>
                {pct(result.joint_campaign_probability)} completed the sequence
              </h3>
              <p>
                {pct(result.deathless_probability)} finished without a death
                across {result.trials} trials.
              </p>
              {result.battles.map((battle, index) => (
                <div className="horizon-row" key={index}>
                  <b>
                    {index + 1}. {battle.name}
                  </b>
                  <span>
                    {battle.reached} reached · {battle.cleared} cleared
                  </span>
                  <span>
                    {pct(battle.cumulative_probability)} through this fight ·
                    95% CI {battle.ci95.map(pct).join("–")}
                  </span>
                </div>
              ))}
            </div>
          )}
          {resultMode === "campaign" && result.mode !== "consecutive" && (
            <>
              {result.battles.map((b, index) => (
                <div key={index}>
                  <h3>Trainer {b.trainer}</h3>
                  <TeamResult
                    result={b.analysis}
                    roster={run.roster}
                    metadata={metadata}
                  />
                </div>
              ))}
            </>
          )}
          {resultMode === "counterfactual" && (
            <>
              <p className="notice">{result.label}</p>
              <h3>Member available</h3>
              <TeamResult
                result={result.available}
                roster={run.roster}
                metadata={metadata}
              />
              <h3>Member unavailable</h3>
              {result.unavailable.no_eligible_team ? (
                <Empty title="No eligible team remains">
                  The roster has no living eligible replacement.
                </Empty>
              ) : (
                <TeamResult
                  result={result.unavailable}
                  roster={run.roster}
                  metadata={metadata}
                />
              )}
            </>
          )}
          {resultMode === "encounters" && (
            <>
              <p>Baseline deathless win: {pct(result.baseline)}</p>
              {result.routes.length ? (
                result.routes.map((r) => (
                  <div className="horizon-row" key={r.route}>
                    <b>{r.route}</b>
                    <span>
                      {(r.expected_deathless_improvement * 100).toFixed(2)}{" "}
                      percentage-point improvement · eligible mass{" "}
                      {pct(r.eligible_probability_mass)}
                    </span>
                  </div>
                ))
              ) : (
                <Empty title="No remaining routes">
                  Consumed routes are excluded by the server.
                </Empty>
              )}
            </>
          )}
          <ul>
            {result.assumptions?.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
          <Evidence data={result} />
        </div>
      )}
    </section>
  );
}
