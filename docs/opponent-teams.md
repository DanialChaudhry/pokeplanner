# Guarded multi-opponent battles

Trainer teams of one to six members can complete battles with forced replacement
after an active member faints. This is **conditional matchup support**, not general switching AI.
The API listing and import report expose `matchup_check_required`; analysis always
checks the actual player team. `supported: true` in the catalog only means the
trainer passes its own mechanics checks.

## Why the boundary is safe

Primary reference: `src/battle/trainer_ai/trainer_ai.c`, `TrainerAI_ShouldSwitch`,
and `src/battle/battle_lib.c`, `BattleAI_PostKOSwitchIn`, at the revision pinned in
[data sources](data-sources.md).

For every possible player active, including benched Pokemon, preflight requires:

1. No learned move on any opponent has super-effective typing. This includes
   depleted PP and status slots, conservatively reflecting source party checks.
2. No opponent has two or more damaging moves that are all type-immune against
   that player. This prevents the `AI_OnlyIneffectiveMoves` switching branch.
3. Existing mechanics restrictions still apply: healthy status, no weather or
   volatile effects, only explicitly allowed abilities, no items, Singles.

Under these restrictions, Perish Song, Wonder Guard, absorbing abilities and
Natural Cure cannot trigger. The two last-hit resistance/immunity switching
branches require a super-effective reserve move, ruled out by condition 1.
The super-effective-move and heavy-stat-boost checks only suppress switching.
This proof remains valid after stat changes, PP depletion and player switches:
none of the supported effects changes types, abilities or learned move identities.
Some safe matchups are intentionally rejected rather than approximated.

After a faint, a sole living reserve is selected directly. Multiple reserves use
the source's post-KO selector described below. The engine resets stages, preserves
HP/PP, and records a replacement event with score evidence. Replacement consumes
no action and the new opponent cannot
execute its predecessor's queued move. Battles use set style: the player receives
no free switch after an opposing faint. No player items, leveling or between-KO
move learning are modeled.

General voluntary switching and trainer items remain unsupported. Partner/tag/
doubles cases, held items, variable move types, weather and volatile states stay
outside the admitted subset. The Singles/no-items domain represents everything
needed for the accepted post-KO branch; no partner fields are needed for Singles.

## Post-KO selection and byte overflow

The pinned [BattleAI_PostKOSwitchIn source](https://github.com/pret/pokeplatinum/blob/c248fb3f8cc9934ded800e489567c5c0eeee92eb/src/battle/battle_lib.c#L7923)
has two stages; `select_post_ko` exposes the selected slot and scoring evidence.

1. Each reserve's attacking type starts with score 40 and applies each distinct
   defender type multiplier. The two attacker-type scores are added into an
   unsigned byte. Mono-type attackers contribute the same type twice. Example:
   Water against Rock/Ground scores 160 per type, so mono Water sums to 320 and
   wraps to 64. Grass/Normal against Rock/Ground sums to 160 + 20 = 180.
   Highest positive scores are checked first, ties in party order. A reserve
   qualifies only if one learned move is super-effective, including status moves
   and depleted PP slots. An immune or neutral dual-type product does not qualify.
2. If none qualify, each reserve move is scored as if used by the **fainted
   battler**, using its level, stats, types and ability. Faint cleanup has already
   reset its stages. A starter pinch ability still activates at zero HP. The raw
   damage assignment wraps to a byte, then STAB/type handling runs, then that
   assignment wraps independently. There is no critical hit or random roll.
   Source status-class moves produce an artificial raw score of 2 (and may get
   STAB/type scaling); actual engine status moves still deal zero damage.
   Candidate stats, HP fraction and PP do not break ties.

The strict `maxScore < score` comparison keeps the first party slot on a tie.
All-zero scores yield sentinel 6; the
[party-menu caller](https://github.com/pret/pokeplatinum/blob/c248fb3f8cc9934ded800e489567c5c0eeee92eb/src/battle/battle_display.c#L4528)
then chooses the first living eligible reserve. No power-1 move is admitted.
The domain stores learned moves compactly; trailing empty cartridge slots only
retain the last score, which cannot change a strict comparison.

Stage 1 is tested independently but is unreachable in accepted multi-team
matchups, because their no-voluntary-switch proof excludes super-effective moves.
It is not permission to remove that proof.

## Evidence

Regression tests cover continuation past the first KO, event timing, state
preservation, stage resets, deterministic replay, immune/super-effective matchup
rejection including player reserves, completed 3–6-member battles and deterministic
replay, byte-overflow/faint-cleanup/status-score vectors, and real API
simulation/persisted retrieval. Existing single-opponent tests remain valid.

The measured dataset has ten trainers that pass trainer-only checks. The three
two-member rivals and Fisherman Andrew require additional checks for the selected
player. The construction checks match 16 of 17 normalized teams.

Reproduce the multi-opponent reports using the supplied synthetic level-10 player.

```powershell
.venv/Scripts/python.exe scripts/validate_early_trainers.py path/to/platinum_trainers.json --two-opponent
.venv/Scripts/python.exe scripts/validate_early_trainers.py path/to/platinum_trainers.json --six-opponent
```

See [two opponents](two-opponent-validation.json) and
[six opponents](six-opponent-validation.json) for 256 trials per matchup.
