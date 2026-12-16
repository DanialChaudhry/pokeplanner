import React from "react";
import { Evidence } from "./components";
import { displayName, pct } from "./model";

// Display the outcome estimates and confidence intervals from a simulation.
export function Metrics({ result }) {
  return (
    <>
      <div className="metrics">
        {[
          ["Win", result.win_probability, "win"],
          ["Deathless win", result.deathless_win_probability, "deathless_win"],
          ["Wipe risk", result.wipe_probability, "wipe"],
        ].map(([label, value, k]) => (
          <div className="metric" key={k}>
            <small>{label}</small>
            <strong>{pct(value)}</strong>
            <div className={`track ${k}`} aria-hidden="true">
              <span style={{ width: pct(value) }} />
            </div>
            {result.ci95?.[k] && (
              <small>
                95% CI {pct(result.ci95[k][0])}–{pct(result.ci95[k][1])}
              </small>
            )}
          </div>
        ))}
        <div className="metric">
          <small>Expected deaths</small>
          <strong>{result.expected_deaths?.toFixed(2) ?? "Unavailable"}</strong>
          <small>
            {result.trials} trials · seed {result.seed}
          </small>
        </div>
      </div>
      <p className="muted">
        Intervals describe sampling error. Mechanics and model uncertainty are
        separate.
      </p>
    </>
  );
}

// Connect the battle summary to individual survival odds and examples of first losses.
export function SimulationResult({ result, roster, metadata }) {
  return (
    <div>
      <Metrics result={result} />
      <div className="panel">
        <h3>Individual survival</h3>
        {Object.entries(result.survival || {}).map(([id, s]) => (
          <div className="survival" key={id}>
            <b>
              {displayName(
                roster.find((p) => p.id === id) || { species_id: id },
                metadata,
              )}
            </b>
            <span>
              {pct(s.probability)} · 95% CI {s.ci95.map(pct).join("–")}
            </span>
            <meter min={0} max={1} value={s.probability}>
              {pct(s.probability)}
            </meter>
          </div>
        ))}
      </div>
      <div className="panel">
        <h3>First losses</h3>
        {result.failure_scenarios?.length > 0 && (
          <>
            <p className="muted">
              Each trial counts once, even if more team members fainted later.
            </p>
            <ol>
              {result.failure_scenarios.map(
                ({ member_id, move, critical, trials, probability }) => (
                  <li key={JSON.stringify([member_id, move, critical])}>
                    <b>
                      {displayName(
                        roster.find((p) => p.id === member_id) || {
                          species_id: member_id,
                        },
                        metadata,
                      )}
                    </b>
                    {" fell to "}
                    {critical && "a critical hit from "}
                    {move.replaceAll("-", " ")}
                    {" in "}
                    {trials} of {result.trials} trials ({pct(probability)}).
                  </li>
                ),
              )}
            </ol>
            <h4>Example battle logs</h4>
          </>
        )}
        {result.failure_paths?.length ? (
          result.failure_paths.map((f, i) => (
            <Evidence
              key={i}
              title={`Trial ${f.trial}: ${f.outcome} · replay seed ${f.seed_text ?? f.seed}`}
              data={{ ...f, seed: f.seed_text ?? f.seed, seed_text: undefined }}
            />
          ))
        ) : (
          <p>
            No failure path was observed in these trials. This does not prove
            zero risk.
          </p>
        )}
      </div>
      <ul className="muted">
        {result.warnings?.map((w) => (
          <li key={w}>{w}</li>
        ))}
      </ul>
      <Evidence
        title="Seed, versions & immutable input hash"
        data={{
          analysis_id: result.analysis_id,
          versions: result.versions,
          seed: result.seed,
          seed_strategy: result.seed_strategy,
          input_hash: result.input_hash,
          runtime_seconds: result.runtime_seconds,
        }}
      />
    </div>
  );
}

// Present the recommended lineup and alternatives in the server's ranking order.
export function TeamResult({ result, roster, metadata }) {
  const rows = [result.recommended, ...(result.alternatives || [])].filter(
    Boolean,
  );

  return (
    <>
      <p className="muted">
        {result.candidates_evaluated} candidates evaluated. Close estimates may
        have overlapping confidence intervals.
      </p>
      {rows.map((row, i) => (
        <div className="panel" key={i}>
          <p className="eyebrow">
            {i === 0 ? "RECOMMENDED" : "ALTERNATIVE " + i}
          </p>
          <h3>
            Lead:{" "}
            {displayName(
              roster.find((p) => p.id === row.lead) || { species_id: row.lead },
              metadata,
            )}
          </h3>
          <p>
            {row.team
              .map((id) =>
                displayName(
                  roster.find((p) => p.id === id) || { species_id: id },
                  metadata,
                ),
              )
              .join(" · ")}
          </p>
          <Metrics result={row.metrics} />
        </div>
      ))}
      <ul>
        {result.assumptions?.map((w) => (
          <li key={w}>{w}</li>
        ))}
      </ul>
      {result.excluded_unsupported?.length > 0 && (
        <p className="notice">
          Excluded unsupported members: {result.excluded_unsupported.join(", ")}
        </p>
      )}
      <Evidence data={result} />
    </>
  );
}
