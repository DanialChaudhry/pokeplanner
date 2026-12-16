# Sources, provenance and data handling

Verified by public repository metadata/references on **2026-10-03**:

| Source | Revision | Redistribution decision |
|---|---|---|
| [Trainer dataset](https://github.com/OttoTonsorialist/pkmn_gen_four_trainer_data) | `4abd408fec9af86dcddf01e72e1401f95cb86b1b` | Creator permission for this project reported by the owner on 2026-10-03; see below |
| [Platinum decompilation](https://github.com/pret/pokeplatinum) | `c248fb3f8cc9934ded800e489567c5c0eeee92eb` | No declared license found; research reference, no source/assets bundled |
| [PKHeX](https://github.com/kwsch/PKHeX) | `542111fc8584ff29c9d1455553b8acd0e1f8a59a` | GPL-3.0 license text inspected; not linked, vendored or copied |

The trainer dataset hash observed locally is
`2bcf6538c7030c2fb99381da730c7f970f8b6d5fe22c1df453e0a53862b6bbc4`.
Original JSON and normalized derivative data remain ignored. Import reports retain
SHA-256 provenance, row errors and per-trainer support. Generated stats are accepted
as user-supplied observed inputs except for the 16 normalized teams checked against primary
trainer construction, including personality, nature and stats. See [AI coverage](ai-coverage.md)
for the exact evidence and its boundaries.

## Creator permission for trainer data

On **2026-10-03**, the project owner reported contacting the dataset's original
creator on Discord. According to the owner, the creator permitted using the files
for this project and expressed no requirement concerning licensing or credit.
This owner-reported permission is the project's basis for using the trainer files;
the absence of a repository license is no longer treated as a blocker to that use.

The Discord exchange was not independently inspected. This records project-specific
permission, not a newly published upstream open-source license or an assignment of
the dataset to this project's MIT license. Source links, revision and hashes remain
for reproducibility even though the owner reports no credit requirement.

The existing offline importer and ignored data directories remain the current
delivery arrangement. This update does not publish or bundle files, and it does
not change the separate source policies for the decompilation or PKHeX.

Secondary [AI reference](https://pokemow.com/Gen4/TrainerAI/) and
[AI notes](https://gist.github.com/lhearachel/ff61af1f58c84c96592b0b8184dba096)
were reachable. Implemented rules were checked against primary source. No secondary
text or game assets are redistributed.

## Evidence map

All decompilation paths below are relative to the pinned revision:

- `src/battle/trainer_ai/trainer_ai.c`: `TrainerAI_Init` (initial 100 scores),
  `TrainerAI_MainSingles` (random highest-score ties), `TrainerAI_ShouldSwitch`
  (no reserve means no switch), `TrainerAI_ShouldUseItem` (separate action branch).
- `src/battle/trainer_ai/script.s`: `Basic_Main`, `Basic_CheckForImmunity`,
  `Basic_CheckLowStatStage_Attack`, `Basic_CheckLowStatStage_Defense`,
  `Basic_CheckClearBodyEffect`, `Basic_CheckSoundproof`.
- `src/battle/battle_lib.c`: `BattleSystem_CalcMoveDamage`,
  `BattleSystem_CalcDamageVariance`, `BattleSystem_CalcCriticalMulti`,
  `sTypeMatchupMultipliers`. The ordinary critical rate is 1/16 and multiplier 2.
- `src/battle/battle_script.c`: `BattleScript_CalcMoveDamage`, `BtlCmd_CalcDamage`.
  Critical and variance precede later STAB/type processing. Tests distinguish
  floor-before-STAB from floor-after-STAB on a low-level example.
- `src/savedata.c`, `include/savedata.h`, `include/constants/savedata/savedata.h`:
  footer fields, signature `0x20060623`, block validation and coherent global counters.
- PKHeX `SAV4Pt.cs`, `SAV4.cs`, `SAV4Sinnoh.cs`, `PK4.cs`, `PokeCrypto.cs` and
  `SAV4BlockDetection.cs`: layout offsets and format facts, cross-checked against
  save footer primary source. Our implementation is original and deliberately narrower.

Numeric save mappings use the same pinned primary `generated/moves.txt` and
`generated/abilities.txt`. The small factual ID mapping is implemented in
`save_review.py`; unknown identifiers remain explicit and unsupported.

## Save data verification (2026-10-04)

The original boxed-stat implementation was audited against pinned primary facts.
Base stats, types and growth families for Magikarp, Turtwig, Chimchar, Piplup,
Starly, Bidoof, Shinx and Burmy match `res/pokemon/<species>/data.json`. All six
growth curves match all 600 level-1..100 thresholds in
[the primary growth table](https://github.com/pret/pokeplatinum/blob/c248fb3f8cc9934ded800e489567c5c0eeee92eb/res/pokemon/.shared/exp_tables.csv).
The explicit level-one zero threshold is necessary; the medium-slow polynomial
alone is negative there. Values beyond the verified family's level-100 cap are
invalid derivation inputs rather than silently corrected source EXP.

[Primary pokemon.c](https://github.com/pret/pokeplatinum/blob/c248fb3f8cc9934ded800e489567c5c0eeee92eb/src/pokemon.c)
provides `SpeciesData_GetLevelAt`, `Pokemon_CalcStats`, the nature-affinity table,
`Pokemon_GetNatureStatValue`, and `BoxPokemon_GetDataBlock`. The reconstruction
uses floor(EV/4), then the level floor, then the nature multiplication/floor;
HP uses its own formula. Only ordinary, explicitly cataloged base forms qualify.
The 32 source shuffle cases state the physical position of each logical block;
the production lexicographic stored order is the inverse of these positions.
Tests state those positions independently and encrypt original four-block vectors.

`scripts/validate_save_facts.py .research` checks each input's Git blob SHA against
the complete pinned tree before comparing catalog/threshold/shuffle/nature facts.
[save-fact-verification.json](save-fact-verification.json) records the exact
revision, source hashes and successful check counts. The raw research files remain
ignored and are not packaged. All review/decoder tests use synthetic inputs; this
does not establish regional retail save compatibility.

## Import process

Obtain a legally usable `platinum_trainers.json` from the linked repository.
Run `platinum import-trainers <path>`. The adapter is offline: it cannot download,
execute, unpack or follow paths in supplied data. Maximum input: 16 MiB, depth 32,
2,000 trainer rows and 1–6 team members. Duplicate source IDs are rejected per row.

The current lookup defines 45 species and 38 learned moves. Unsupported
species/moves prevent normalization; unsupported flags/items/team shape prevent
analysis even when normalization succeeds. Empty player rows and doubles are rejected.
Review `data/trainers.coverage.json`; **support concerns mechanics, not data authenticity**.

Dependencies are exactly pinned in `requirements.lock`; direct dependencies are also
in `pyproject.toml`. Build dependency: setuptools 82.0.1. On 2026-10-03,
`pip-audit --no-deps --disable-pip -r requirements.lock` reported no known vulnerabilities.
This is an advisory lookup, not a guarantee or comprehensive upstream license audit.
## Practice lineups

The nine scenarios are hand-built exercises. Each member uses a Hardy nature,
15 IVs per stat, zero EVs and full HP and PP. The lineups use a selection of
moves available by the stated level, machine or tutor. They do not model
when a player can acquire a species, reach a tutor or obtain a machine.

Run `python scripts/compare_demos.py` to reproduce the results offline.
With the pinned research checkout, `python scripts/validate_practice.py .research`
checks Git blob hashes, species identifiers, types and base stats, nature and
ability identifiers, move identifiers and the 24 added move definitions. It
checks each lineup against its learnsets and supported abilities. The script
uses the same tree as the save checks. Store new source files as `practice-`
followed by their path with slashes replaced by hyphens. Existing filenames
for enums, Magikarp and Burmy are specified in the script.
