import React, { useState } from "react";
import { Field, Errors } from "./components";
import { STAT_FIELDS, TYPES, blankPokemon, validatePokemon } from "./model";

// Edit a local copy of a roster member or an imported record under review.
export default function PokemonForm({
  initial,
  metadata,
  onSave,
  onCancel,
  sourceLocked = false,
  calculated,
  initiallyCalculated = false,
  deadLocked = false,
  title = "Member details",
}) {
  const [p, setP] = useState(() => structuredClone(initial || blankPokemon()));

  // For a new member, current HP follows max HP until the user edits it.
  // Keep imported health explicit, even when the save leaves it unknown.
  const [manualHealth, setManualHealth] = useState(
    Boolean((initial?.hp !== undefined && initial.hp !== "") || sourceLocked),
  );
  const [errors, setErrors] = useState([]);
  const [useCalculated, setUseCalculated] = useState(initiallyCalculated);

  // Update one field while retaining any other edits made in the same render cycle.
  const change = (key, value) => setP((old) => ({ ...old, [key]: value }));

  // Validate the chosen stat source before handing the member back to the parent.
  function submit(e) {
    e.preventDefault();
    const member = useCalculated
      ? { ...p, level: calculated.level, stats: calculated.stats }
      : p;

    const errors = validatePokemon(member);
    setErrors(errors);
    if (!errors.length) onSave(member, useCalculated);
  }

  const species = metadata.species.find((s) => s.id === p.species_id);
  return (
    <form className="panel editor" onSubmit={submit}>
      <div className="section-head">
        <h3>{title}</h3>
        <button type="button" className="quiet" onClick={onCancel}>
          Close editor
        </button>
      </div>
      {!!errors.length && <Errors error={errors.join("\n")} />}
      {calculated && (
        <label className="check">
          <input
            type="checkbox"
            checked={useCalculated}
            onChange={(e) => setUseCalculated(e.target.checked)}
          />
          Use calculated level and stats. Enter current HP, status and location
          yourself.
        </label>
      )}
      <div className="form-grid">
        <Field label="Member ID">
          <input
            required
            value={p.id}
            disabled={sourceLocked || deadLocked}
            onChange={(e) => change("id", e.target.value)}
          />
        </Field>
        <Field label="Nickname">
          <input
            value={p.nickname || ""}
            maxLength={40}
            onChange={(e) => change("nickname", e.target.value)}
          />
        </Field>
        <Field
          label="Species"
          hint="This catalog covers a small verified subset."
        >
          <select
            required
            value={p.species_id}
            disabled={sourceLocked}
            onChange={(e) => {
              const s = metadata.species.find((s) => s.id === +e.target.value);
              setP({
                ...p,
                species_id: +e.target.value,
                types: s?.types || [],
              });
            }}
          >
            <option value="">Choose species</option>
            {!species && p.species_id && (
              <option value={p.species_id}>
                Species {p.species_id} (outside catalog)
              </option>
            )}
            {metadata.species.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} · #{s.id}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Form">
          <input
            type="number"
            min={0}
            max={31}
            value={p.form || 0}
            disabled={sourceLocked}
            onChange={(e) => change("form", +e.target.value)}
          />
        </Field>
        <Field label="Level">
          <input
            required
            type="number"
            min={1}
            max={100}
            disabled={useCalculated}
            value={useCalculated ? calculated.level : p.level}
            onChange={(e) =>
              change("level", e.target.value === "" ? "" : +e.target.value)
            }
          />
        </Field>
        <Field label="Location">
          <select
            required
            value={p.location}
            disabled={deadLocked}
            onChange={(e) => change("location", e.target.value)}
          >
            <option value="">Choose disposition</option>
            {metadata.locations.map((l) => (
              <option value={l} key={l}>
                {l}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Primary type">
          <select
            required
            value={p.types[0] || ""}
            onChange={(e) =>
              change("types", [e.target.value, ...p.types.slice(1)])
            }
          >
            <option value="">Choose type</option>
            {TYPES.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </Field>
        <Field label="Secondary type">
          <select
            value={p.types[1] || ""}
            onChange={(e) =>
              change(
                "types",
                e.target.value
                  ? [p.types[0], e.target.value]
                  : p.types.slice(0, 1),
              )
            }
          >
            <option value="">None</option>
            {TYPES.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </Field>
        <Field label="Ability">
          <select
            value={p.ability || ""}
            onChange={(e) => change("ability", e.target.value || null)}
          >
            <option value="">Unknown / none</option>
            {p.ability &&
              !metadata.abilities.some((a) => a.id === p.ability) && (
                <option>{p.ability}</option>
              )}
            {metadata.abilities.map((a) => (
              <option key={a.id}>{a.id}</option>
            ))}
          </select>
        </Field>
        <Field
          label="Held item"
          hint="Unimplemented items will fail support checks."
        >
          <input
            value={p.held_item || ""}
            onChange={(e) => change("held_item", e.target.value || null)}
          />
        </Field>
        <Field
          label="Current HP"
          hint={
            !manualHealth && p.location !== "dead"
              ? "Starts at maximum HP. Enter a different value for an injured member."
              : undefined
          }
        >
          <input
            required
            type="number"
            min={0}
            max={999}
            value={p.hp}
            disabled={deadLocked}
            onChange={(e) => {
              setManualHealth(true);
              change("hp", e.target.value === "" ? "" : +e.target.value);
            }}
          />
        </Field>
        <Field label="Status">
          <select
            required
            value={p.status}
            onChange={(e) => change("status", e.target.value)}
          >
            <option value="">Choose observed status</option>
            {[
              "healthy",
              "burn",
              "poison",
              "paralysis",
              "sleep",
              "freeze",
              "toxic",
            ].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </Field>
      </div>
      <fieldset>
        <legend>Observed maximum stats</legend>
        <p className="muted">
          Enter the values shown in your game. No stats are guessed.
        </p>
        <div className="stat-grid">
          {STAT_FIELDS.map((k) => (
            <Field
              key={k}
              label={k === "hp" ? "Maximum HP" : k.replaceAll("_", " ")}
            >
              <input
                required
                type="number"
                min={1}
                max={999}
                disabled={useCalculated}
                value={
                  useCalculated ? calculated.stats[k] : (p.stats?.[k] ?? "")
                }
                onChange={(e) => {
                  const value = e.target.value === "" ? "" : +e.target.value;
                  setP({
                    ...p,
                    stats: { ...p.stats, [k]: value },
                    hp:
                      k === "hp" && !manualHealth && p.location !== "dead"
                        ? value
                        : p.hp,
                  });
                }}
              />
            </Field>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>Moves & current PP</legend>
        {p.moves.map((m, i) => (
          <div className="move-row" key={i}>
            <Field label={`Move ${i + 1}`}>
              <select
                required
                value={m.move}
                onChange={(e) =>
                  change(
                    "moves",
                    p.moves.map((x, j) =>
                      j === i ? { ...x, move: e.target.value } : x,
                    ),
                  )
                }
              >
                <option value="">Choose move</option>
                {m.move && !metadata.moves.some((x) => x.id === m.move) && (
                  <option>{m.move}</option>
                )}
                {metadata.moves.map((x) => (
                  <option key={x.id}>{x.id}</option>
                ))}
              </select>
            </Field>
            <Field label={`PP ${i + 1}`}>
              <input
                required
                type="number"
                min={0}
                max={64}
                value={m.pp}
                onChange={(e) =>
                  change(
                    "moves",
                    p.moves.map((x, j) =>
                      j === i
                        ? {
                            ...x,
                            pp: e.target.value === "" ? "" : +e.target.value,
                          }
                        : x,
                    ),
                  )
                }
              />
            </Field>
            <button
              className="quiet"
              type="button"
              aria-label={`Remove move ${i + 1}`}
              onClick={() =>
                change(
                  "moves",
                  p.moves.filter((_, j) => j !== i),
                )
              }
            >
              Remove
            </button>
          </div>
        ))}
        <button
          className="secondary"
          type="button"
          disabled={p.moves.length >= 4}
          onClick={() => change("moves", [...p.moves, { move: "", pp: "" }])}
        >
          Add move
        </button>
      </fieldset>
      <Field label="Encounter location">
        <input
          value={p.encounter || ""}
          onChange={(e) => change("encounter", e.target.value || null)}
        />
      </Field>
      <details>
        <summary>Nature, IVs, EVs & battle stages</summary>
        <div className="form-grid">
          <Field label="Nature index (0–24)">
            <input
              type="number"
              min={0}
              max={24}
              value={p.nature ?? ""}
              disabled={sourceLocked}
              onChange={(e) =>
                change("nature", e.target.value === "" ? null : +e.target.value)
              }
            />
          </Field>
          {["ivs", "evs"].map((k) => (
            <Field
              key={k}
              label={`${k.toUpperCase()} (six comma-separated values)`}
              hint="HP, attack, defense, speed, special attack, special defense"
            >
              <input
                value={p[k]?.join(", ") || ""}
                disabled={sourceLocked}
                onChange={(e) =>
                  change(
                    k,
                    e.target.value
                      ? e.target.value.split(",").map((x) => +x.trim())
                      : null,
                  )
                }
              />
            </Field>
          ))}
          {Object.keys(p.stages || {}).map((k) => (
            <Field key={k} label={`${k.replaceAll("_", " ")} stage`}>
              <input
                type="number"
                min={-6}
                max={6}
                value={p.stages[k]}
                onChange={(e) =>
                  change("stages", { ...p.stages, [k]: +e.target.value })
                }
              />
            </Field>
          ))}
        </div>
      </details>
      {sourceLocked && (
        <p className="muted">
          Source identity, personality, experience, IVs and EVs are preserved
          from the draft.
        </p>
      )}
      <div className="actions">
        <button className="primary">Apply member</button>
        <button type="button" className="quiet" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
