import React, { useState } from "react";
import { pct } from "./model";
import Replay, { moveLabel } from "./Replay";

// Keep the field, label and preferred sort direction together for each column.
const columns = [
  ["deathless_win_probability", "Deathless", "deathless_win"],
  ["win_probability", "Win", "win"],
  ["wipe_probability", "Wipe", "wipe"],
  ["expected_deaths", "Avg. deaths", null],
];

// Format move identifiers while keeping complete opening labels intact.
function label(row) {
  return row.move.includes(" ") ? row.move : moveLabel(row.move);
}

// The guarantee is a separate bounded search. Never infer it from a trial percentage.
export default function OpeningTable({ rows }) {
  const [mode, setMode] = useState("crits");
  const [sort, setSort] = useState({
    key: "deathless_win_probability",
    descending: true,
  });
  const [expanded, setExpanded] = useState(null);
  const [intervals, setIntervals] = useState(false);
  const [showAll, setShowAll] = useState(false);

  // Reverse the active column or choose the metric's natural ranking direction.
  function sortBy(key) {
    setExpanded(null);
    setSort({
      key,
      descending:
        key === sort.key
          ? !sort.descending
          : !["wipe_probability", "expected_deaths"].includes(key),
    });
  }

  // Keep proven lines first even when the user changes the secondary ordering.
  const ranked = [...rows].sort(
    (a, b) =>
      Number(b.guarantees[mode]) - Number(a.guarantees[mode]) ||
      (sort.descending ? -1 : 1) * (a[sort.key] - b[sort.key]) ||
      b.deathless_win_probability - a.deathless_win_probability,
  );

  return (
    <section className="comparison">
      <div className="desk-title">
        <h2>Opening results</h2>
        <span>
          Full HP · {rows[0].trials} trials each · Seed {rows[0].seed}
        </span>
      </div>
      <div className="filters">
        <label>
          Rank deathless guarantees first{" "}
          <select
            value={mode}
            onChange={(e) => {
              setMode(e.target.value);
              setExpanded(null);
            }}
          >
            <option value="crits">Enemy always crits</option>
            <option value="no-crits">No critical hits</option>
          </select>
        </label>
        <label>
          <input
            type="checkbox"
            checked={intervals}
            onChange={(e) => setIntervals(e.target.checked)}
          />{" "}
          95% intervals
        </label>
      </div>
      <p className="muted">
        Calculator edits leave these results unchanged. Trial estimates use the
        battle engine’s sampled rolls and automatic follow-ups. Guarantees use
        your lowest rolls and the opponent’s highest, across modeled move
        choices, accuracy checks and speed ties. “None found” means the search
        could not prove a deathless win.
      </p>
      {intervals && (
        <p>
          Intervals measure sampling error only. They exclude uncertainty in the
          battle model.
        </p>
      )}
      <table
        id="opening-results-table"
        className="odds"
        aria-label="Opening results"
      >
        <thead>
          <tr>
            <th scope="col">Opening / replay</th>
            {columns.map(([key, title]) => (
              <th
                scope="col"
                key={key}
                aria-sort={
                  sort.key === key
                    ? sort.descending
                      ? "descending"
                      : "ascending"
                    : "none"
                }
              >
                <button onClick={() => sortBy(key)}>
                  {title}{" "}
                  {sort.key === key ? (sort.descending ? "↓" : "↑") : ""}
                </button>
              </th>
            ))}
            <th scope="col">Guarantee</th>
          </tr>
        </thead>
        <tbody>
          {(showAll ? ranked : ranked.slice(0, 3)).map((row) => {
            const id = row.analysis_id;
            const open = expanded === id;
            return (
              <React.Fragment key={id}>
                <tr className="result-line" data-open={open}>
                  <th scope="row">
                    <button
                      aria-expanded={open}
                      onClick={() => setExpanded(open ? null : id)}
                    >
                      {open ? "−" : "+"} {label(row)}
                      {row.custom ? " · Custom" : ""}
                    </button>
                  </th>
                  {columns.map(([key, title, ci]) => (
                    <td key={key} data-title={title}>
                      {ci ? pct(row[key]) : (row[key]?.toFixed(2) ?? "—")}
                      {intervals && row.ci95?.[ci] && (
                        <small>{row.ci95[ci].map(pct).join("–")}</small>
                      )}
                    </td>
                  ))}
                  <td data-title="Guarantee">
                    {row.guarantees[mode] ? (
                      <b className="proof">Deathless</b>
                    ) : (
                      "None found"
                    )}
                  </td>
                </tr>
                {open && (
                  <tr>
                    <td colSpan={6} className="line-detail">
                      <Replay rows={rows} initial={{ id, mode }} inline />
                    </td>
                  </tr>
                )}
              </React.Fragment>
            );
          })}
        </tbody>
      </table>
      {ranked.length > 3 && (
        <button
          type="button"
          className="text-action"
          aria-controls="opening-results-table"
          aria-expanded={showAll}
          onClick={() => {
            setShowAll(!showAll);
            setExpanded(null);
          }}
        >
          {showAll
            ? "Show top 3 openings"
            : `Show all ${ranked.length} openings`}
        </button>
      )}
    </section>
  );
}
