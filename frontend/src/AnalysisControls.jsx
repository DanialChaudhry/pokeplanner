import React, { useState, useEffect } from "react";
import { get } from "./api";
import { Field, Errors, Empty, Evidence } from "./components";

// Search trainers as the user types and show which battles need more checks.
export function TrainerPicker({ value, onChange }) {
  const [query, setQuery] = useState(""),
    [supported, setSupported] = useState(false),
    [major, setMajor] = useState(false),
    [rows, setRows] = useState([]),
    [error, setError] = useState(null),
    [loading, setLoading] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    const timer = setTimeout(
      () =>
        get(
          `trainers?query=${encodeURIComponent(query)}&supported_only=${supported}&major_only=${major}`,
        )
          .then((data) => {
            if (active) {
              setRows(data);
              setError(null);
            }
          })
          .catch((e) => active && setError(e))
          .finally(() => active && setLoading(false)),
      200,
    );

    // Clearing the timer handles pending searches. The flag also covers requests in
    // flight.
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [query, supported, major]);

  return (
    <div className="panel">
      <h2>Choose an opponent</h2>
      <Field label="Search trainers">
        <input
          type="search"
          value={query}
          placeholder="Name, ID, location or species"
          onChange={(e) => setQuery(e.target.value)}
        />
      </Field>
      <div className="actions">
        <label className="check">
          <input
            type="checkbox"
            checked={supported}
            onChange={(e) => setSupported(e.target.checked)}
          />
          Supported only
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={major}
            onChange={(e) => setMajor(e.target.checked)}
          />
          Major battles only
        </label>
      </div>
      <Errors error={error} />
      {loading && <p role="status">Searching trainers…</p>}
      <div className="trainer-list">
        {rows.map((t) => (
          <div className="trainer-row" key={t.id}>
            <button
              className={`trainer ${value?.id === t.id ? "selected" : ""}`}
              aria-pressed={value?.id === t.id}
              onClick={() => onChange(t)}
            >
              <span>
                <b>{t.name}</b>
                <small>
                  {t.location || "Location not supplied"} ·{" "}
                  {t.team_summary
                    .map((p) => `${p.name} Lv ${p.level}`)
                    .join(", ")}
                </small>
              </span>
              <span className={`pill ${t.supported ? "green" : "amber"}`}>
                {t.supported ? "Trainer checks pass" : "Unsupported"}
              </span>
            </button>
            {value?.id === t.id && (
              <>
                <p className="muted">
                  {t.matchup_check_required
                    ? "Your specific matchup needs an additional support check."
                    : "Analysis will also check your roster and battle state."}
                </p>
                <Errors
                  error={t.problems.length ? { problems: t.problems } : null}
                />
                <Evidence
                  title="Trainer support & primary-source evidence"
                  data={t}
                />
              </>
            )}
          </div>
        ))}
      </div>
      {!loading && !rows.length && (
        <Empty title="No matching trainers">
          Try a broader search or import your trainer catalog using the setup
          guide.
        </Empty>
      )}
    </div>
  );
}

// Show only the limits that apply to the selected simulation or team search.
export function BudgetFields({
  budget,
  onChange,
  search = false,
  fixedParty = false,
}) {
  return (
    <fieldset>
      <legend>Analysis budget</legend>
      <div className="form-grid">
        {[
          ["trials", "Trials", 1, search ? 1000 : 10000],
          ["seed", "Seed", 0, Number.MAX_SAFE_INTEGER],
          ["max_seconds", "Time budget (seconds)", 1, 60],
          ...(fixedParty
            ? []
            : search
              ? [
                  ["team_size", "Team size", 1, 6],
                  ["max_candidates", "Candidate limit", 1, 32],
                ]
              : [["max_turns", "Turn limit", 1, 500]]),
        ].map(([k, l, min, max]) => (
          <Field key={k} label={l}>
            <input
              type="number"
              required
              min={min}
              max={max}
              value={budget[k]}
              onChange={(e) => onChange({ ...budget, [k]: +e.target.value })}
            />
          </Field>
        ))}
      </div>
    </fieldset>
  );
}
