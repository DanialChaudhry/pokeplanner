import React, { useState } from "react";
import { get, post, upload } from "./api";
import { Field, Errors, Empty, Evidence } from "./components";
import PokemonForm from "./PokemonForm";
import { reviewPokemon, displayName } from "./model";

// Guide a save from upload through individual decisions to a reviewed run.
export default function SaveImport({ metadata, onRun }) {
  const [draft, setDraft] = useState(null),
    [id, setId] = useState(""),
    [runId, setRunId] = useState(""),
    [cap, setCap] = useState(100),
    [decisions, setDecisions] = useState({}),
    [editor, setEditor] = useState(null),
    [ack, setAck] = useState(false),
    [error, setError] = useState(null),
    [busy, setBusy] = useState(false),
    [outcome, setOutcome] = useState(null);

  const [recent, setRecent] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("pokeplanner-drafts") || "[]");
    } catch {
      return [];
    }
  });

  // Open a draft, clear prior decisions and remember its ID for later review.
  function accept(d) {
    setDraft(d);
    setId(d.draft_id);
    setDecisions({});
    setAck(false);
    setRunId("");
    setCap(100);
    setOutcome(null);
    setEditor(null);

    const ids = [d.draft_id, ...recent.filter((x) => x !== d.draft_id)].slice(
      0,
      10,
    );
    setRecent(ids);
    try {
      localStorage.setItem("pokeplanner-drafts", JSON.stringify(ids));
    } catch {
      // The draft ID remains available for manual reopening.
    }
  }

  // Keep upload, reopen and review requests on the same loading and error path.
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

  // Check the upload size locally before sending the save for extraction.
  async function uploadFile(file) {
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      setError("Save file exceeds the 2 MiB upload limit.");
      return;
    }
    await perform(async () => accept(await upload(file)));
  }

  const rows = draft?.review_records || [];
  const complete = rows.length > 0 && rows.every((r) => decisions[r.record_id]);

  // Submit one decision per record and link the draft to its newly created run.
  async function commit() {
    await perform(async () => {
      const data = await post(
        `imports/saves/${encodeURIComponent(draft.draft_id)}/review`,
        {
          run_id: runId,
          level_cap: cap,
          acknowledge_experimental: ack,
          // Submit decisions in source order so reviewing the box first cannot
          // reorder the party.
          decisions: rows.map((r) => decisions[r.record_id]),
        },
      );
      setOutcome(data);
      setDraft({ ...draft, reviewed_run_id: data.run.id });
    });
  }

  return (
    <section className="workspace">
      <div className="section-head">
        <div>
          <p className="eyebrow">SAVE / EXPLICIT REVIEW</p>
          <h1>Bring your run in.</h1>
        </div>
      </div>
      <Errors error={error} />
      <p className="lede">
        Upload a raw Platinum save, then decide which records belong in your
        living roster. Review creates a new run; your save stays unchanged.
      </p>
      <div className="panel">
        <Field label="Upload .sav file">
          <input
            type="file"
            accept=".sav,.bin"
            disabled={busy}
            onChange={(e) => uploadFile(e.target.files[0])}
          />
        </Field>
        <p className="muted">
          Only the documented raw 512 KiB format is supported. Retail
          compatibility remains unverified. The server retains extracted draft
          records, not raw save bytes.
        </p>
      </div>
      <form
        className="panel"
        onSubmit={(e) => {
          e.preventDefault();
          perform(async () =>
            accept(await get(`imports/saves/${encodeURIComponent(id)}`)),
          );
        }}
      >
        <Field label="Reopen draft ID">
          <input required value={id} onChange={(e) => setId(e.target.value)} />
        </Field>
        <button className="secondary" disabled={busy}>
          Reopen draft
        </button>
        {recent.length > 0 && (
          <div className="recent">
            <span>Recent draft IDs on this device:</span>
            {recent.map((x) => (
              <button
                type="button"
                className="quiet"
                key={x}
                onClick={() =>
                  perform(async () =>
                    accept(await get(`imports/saves/${encodeURIComponent(x)}`)),
                  )
                }
              >
                {x}
              </button>
            ))}
          </div>
        )}
      </form>
      {busy && <p role="status">Processing save review…</p>}
      {!draft && (
        <Empty title="Review starts with a save">
          You can reopen an extracted draft later using its persistent ID.
        </Empty>
      )}
      {draft && (
        <>
          <div className="panel">
            <p className="eyebrow">DRAFT {draft.draft_id}</p>
            <h2>{rows.length} records to review</h2>
            <ul>
              {draft.warnings?.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
            <Evidence
              title="Parser and source provenance"
              data={{
                parser: draft.parser,
                format: draft.format,
                source_hash: draft.source_hash,
                selected_partitions: draft.selected_partitions,
              }}
            />
          </div>
          {draft.reviewed_run_id ? (
            <div className="panel">
              <h3>Review already committed</h3>
              <p>
                Run {draft.reviewed_run_id} was created. A committed draft
                cannot be reviewed again.
              </p>
              <button
                className="primary"
                onClick={() =>
                  perform(async () =>
                    onRun(
                      await get(
                        `runs/${encodeURIComponent(draft.reviewed_run_id)}`,
                      ),
                    ),
                  )
                }
              >
                Open reviewed run
              </button>
              {outcome && (
                <>
                  <Errors
                    error={
                      outcome.support_problems?.length
                        ? { problems: outcome.support_problems }
                        : null
                    }
                  />
                  <ul>
                    {outcome.warnings?.map((w) => (
                      <li key={w}>{w}</li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          ) : (
            <>
              <p role="status">
                {Object.keys(decisions).length} of {rows.length} records decided
              </p>
              {rows.map((row, i) => (
                <article className="panel" key={row.record_id}>
                  <div className="section-head">
                    <div>
                      <p className="eyebrow">
                        RECORD {i + 1} / {row.record_id}
                      </p>
                      <h3>{displayName(row.suggested, metadata)}</h3>
                    </div>
                    <span className="pill">
                      {decisions[row.record_id]?.pokemon
                        ? "Included"
                        : decisions[row.record_id]
                          ? "Excluded"
                          : "Needs review"}
                    </span>
                  </div>
                  <p className="muted">
                    Unresolved: {row.unresolved_fields.join(", ")}.{" "}
                    {row.warnings.join(" ")}
                  </p>
                  {row.derived_suggestions && (
                    <Evidence
                      title="Calculated stats and source inputs"
                      data={row.derived_suggestions}
                    />
                  )}
                  <div className="actions">
                    <button
                      className="secondary"
                      disabled={
                        busy ||
                        draft.records.find((r) => r.id === row.record_id)?.egg
                      }
                      onClick={() =>
                        setEditor({
                          row,
                          index: i,
                          pokemon:
                            decisions[row.record_id]?.pokemon ||
                            reviewPokemon(row.suggested),
                        })
                      }
                    >
                      Review / include record {i + 1}
                    </button>
                    <Field label={`Exclusion reason ${i + 1}`}>
                      <input
                        value={decisions[row.record_id]?.exclusion_reason || ""}
                        placeholder="Why is this record excluded?"
                        onChange={(e) => {
                          const copy = { ...decisions };
                          if (e.target.value.trim())
                            copy[row.record_id] = {
                              record_id: row.record_id,
                              exclusion_reason: e.target.value,
                            };
                          else delete copy[row.record_id];
                          setDecisions(copy);
                        }}
                      />
                    </Field>
                  </div>
                  {editor?.row.record_id === row.record_id && (
                    <PokemonForm
                      key={row.record_id}
                      initial={editor.pokemon}
                      calculated={row.derived_suggestions}
                      initiallyCalculated={
                        decisions[row.record_id]?.use_derived_stats
                      }
                      metadata={metadata}
                      sourceLocked
                      title={`Review record ${i + 1}`}
                      onSave={(pokemon, useDerivedStats) => {
                        setDecisions({
                          ...decisions,
                          [row.record_id]: {
                            record_id: row.record_id,
                            pokemon,
                            use_derived_stats: useDerivedStats,
                          },
                        });
                        setEditor(null);
                      }}
                      onCancel={() => setEditor(null)}
                    />
                  )}
                </article>
              ))}
              <form
                className="panel"
                onSubmit={(e) => {
                  e.preventDefault();
                  commit();
                }}
              >
                <h3>Create reviewed run</h3>
                <div className="form-grid">
                  <Field label="New run ID">
                    <input
                      required
                      pattern="[A-Za-z0-9_.:-]+"
                      maxLength={80}
                      value={runId}
                      onChange={(e) => setRunId(e.target.value)}
                    />
                  </Field>
                  <Field label="Imported run level cap">
                    <input
                      type="number"
                      min={1}
                      max={100}
                      value={cap}
                      onChange={(e) => setCap(+e.target.value)}
                    />
                  </Field>
                </div>
                <label className="check">
                  <input
                    type="checkbox"
                    required
                    checked={ack}
                    onChange={(e) => setAck(e.target.checked)}
                  />
                  I reviewed every record and acknowledge experimental save
                  compatibility.
                </label>
                <button
                  className="primary"
                  disabled={busy || !!editor || !complete || !ack}
                >
                  Commit review
                </button>
              </form>
            </>
          )}
        </>
      )}
    </section>
  );
}
