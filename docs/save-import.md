# Save import: precise scope and review

The raw adapter is **experimental and partial**. It accepts a 524288-byte layout
with Platinum general block size `0xCF2C`, storage size `0x121E4` beginning at
`0xCF2C`, and mirror partition at `0x40000`. These layout facts are derived from
the pinned [sources](data-sources.md). It has synthetic fixtures, **no independently
verified retail US/EU save fixture**. Region is not authenticated by the layout.

```powershell
.venv/Scripts/platinum inspect-save path/to/run.sav
.venv/Scripts/platinum import-save path/to/run.sav > data/save-draft.json
```

The HTTP equivalent is `POST /api/v1/imports/saves` with raw bytes and
`Content-Type: application/octet-stream`. It does not accept a multipart upload.
No filename is used; no raw bytes are stored, logged or uploaded to third parties.
The HTTP service stores extracted records and review decisions locally so review
can resume after restart. CLI extraction still writes a draft to stdout only.

## What is checked

1. Exact raw size; unknown wrappers/truncation are rejected.
2. Footer declared size, Platinum signature, block ID and CRC16 of the block body.
3. Newest valid major/minor counters per block. Rollover is rejected. Equal-counter
   different payloads and incoherent general/PC generations are rejected.
4. Party count 1–6 and each occupied record's checksum after XOR decryption.
5. Personality-driven block reordering, Gen IV species/move/ability ranges.
6. Party level/stat/HP invariants after decoding the party extension.

The game supports recovery branches this adapter deliberately rejects. CRCs detect
corruption; they do not authenticate a game version or make hostile input trusted.

## Draft fields

Party and 18×30 PC slots are scanned. The draft retains numeric species/form,
personality/nature, ability/item IDs, experience, IVs, EVs, move IDs/PP/PP Ups,
egg flag, met-location ID and original slot. Party records include HP, level,
stats and status bits. PC HP/level/stats and decoded nicknames remain **null**.
The IV/EV order is explicitly recorded. Empty records are not treated as Pokemon.

Every review row now includes `derived_suggestions`, either null or a separate
`{level, stats, evidence}` candidate. The upload/GET workflow exposes this through
the existing API without changing raw boxed records or the default `suggested`
level/stats nulls. The evidence records the rule version, pinned primary revision,
species file, growth table, calculation source, and actual EXP/IV/EV/nature inputs.
Only verified base-form species with valid inputs qualify. Eggs, unknown species,
forms and growth curves, invalid EV totals, and EXP above the growth-family cap
stay unresolved with a reason. All six Gen IV growth curves are implemented;
species coverage remains limited to the verified catalog.

To accept a candidate, copy its level/stats into the completed Pokemon, explicitly
provide current HP/status and party/box/dead placement, and set that decision's
`use_derived_stats: true`. The server recomputes from the original record, rejects
changed source identity or mismatched derived values, and appends
`:boxed-gen4-stats-v1@<primary-revision>` to provenance. Alternatively, the optional
request-level `derive_boxed_stats: true` requires verified derived level/stats for
every included box record. Both flags default to false; exclusions still require
an explicit reason and cannot accept derivation. Derived maximum stats never set
current HP, status, or alive/dead state.

Python callers may use `prepare_draft(..., derive_boxed_stats=True)` to promote
candidate level/stats into `suggested` (and evidence into `derivation`) while HP,
status and placement still require manual review. No new API route/query option
is required to use the separate candidates or decision flags.

All records have `location: unreviewed`, and the response has
`analysis_allowed: false`. This is a record draft, not yet the canonical `Run`.
The HTTP response adds `draft_id` and `review_records`: canonical suggestions,
unresolved fields, and warnings. The catalog maps 38 learned move IDs, 22 ability IDs and
45 base-form species. Automatic boxed level and stat reconstruction is
limited to the eight species with verified growth data. Unmapped IDs remain
explicit `move-N`, `ability-N`, or `item-N` values, never neutral defaults.
`GET /api/v1/metadata` exposes this catalog for manual-entry/review controls.

Reopen with `GET /api/v1/imports/saves/{draft_id}`. Submit
`POST /api/v1/imports/saves/{draft_id}/review` with `run_id`,
`acknowledge_experimental: true`, optional `level_cap`, `consumed_encounters`,
`completed_trainers`, and a `decisions` array. Each decision contains `record_id`
and exactly one of:

- `pokemon`: the completed canonical Pokemon object based on `suggested`.
- `exclusion_reason`: a nonblank explanation for omitting that source record.

Every extracted record needs exactly one decision. For included records, resolve
party/box/dead placement, types, level, HP, stats and status; review nickname,
encounter history, moves, ability and held item. Unknown PC health is not healed.
Source species/form/personality/nature/experience/IVs/EVs and record identity are
preserved; the server sets provenance. Eggs require exclusion. At least one record
must remain; exclusion reasons are retained in the audit.

Successful review creates revision 1 of a **new** reviewed run and atomically
records decisions against the draft. Existing run IDs and repeated submissions
return 409. Run-ID conflicts do not consume the draft. Missing/duplicate/unknown
records, unresolved placement and changed source identity return 422. A reviewed
run may still contain unsupported mechanics: the response lists `support_problems`,
and analysis still enforces preflight. Review does not establish retail compatibility
or move acquisition legality.

`saves.SaveParser` is also a tested external-adapter boundary. It requires an
unreviewed normalized Run and an upload-matching hash. It never trusts a parser
to bypass review. No compatible third-party parser is shipped.

## Evidence and remaining acceptance work

`tests/test_raw_save.py` independently writes synthetic blocks and PK4 records;
tests decryption/reordering, mirror selection, party/PC extraction, corruption,
ambiguity and size fuzzing. It specifies primary A/B/C/D positions independently
of the production helper and exercises all 32 PID indices in both 136-byte box
and 236-byte party vectors (64 cases), including all 24 permutations and the eight
repeated indices. `tests/test_save_stats.py` tests primary numeric thresholds,
level-1/100 and cap boundaries, invalid inputs, all 25 natures, and EV/level/nature
rounding. `tests/test_adapters.py` covers the normalized adapter
contract. `tests/test_save_review.py` covers upload-to-review-to-analysis, durable
draft retrieval, exclusions, unknown preservation, source identity, replay and
run-ID conflict rollback. No fixture contains a personal save or ROM.

The offline `scripts/validate_save_facts.py .research` check verifies research
bytes against the pinned Git tree and compares eight species, all 600 thresholds,
1,788 growth boundaries, 32 block-position indices, and all 25 nature affinities
against primary facts. [The recorded report](save-fact-verification.json) retains
source paths and hashes. This is source/synthetic evidence, not retail validation.

Retail validation requires comparisons with an independent parser on permitted,
sanitized saves and a record of the tested region and revision. Further work
includes expanding canonical metadata and decoding nicknames.
