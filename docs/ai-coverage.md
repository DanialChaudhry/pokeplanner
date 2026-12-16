# Source-derived trainer AI coverage

## Playable coverage and data evidence

The original dataset has 928 rows. This importer now classifies 200 rows as
NONE/DUMMY/UNUSED using the pinned primary trainer-ID enum. Repeated Rattata teams
are not used as a heuristic for this classification. These rows remain visible
in the coverage report with `UNUSED_TRAINER`, not as playable trainers.

Ten configurations match primary data and pass trainer checks. Multi-member teams also require a player-specific check.

| Dataset ID | Battle | Opponent | AI modules |
|---|---|---|---|
| pt-1 | Youngster Tristan | Starly | Basic |
| pt-2 | Youngster Logan | Burmy | Basic |
| pt-10 | Youngster Tyler | Magikarp | Basic |
| pt-850 | Opening rival, Route 201 | Turtwig | Basic, Evaluate Attack, Prioritize Extremes |
| pt-851 | Opening rival, Route 201 | Chimchar | Basic, Evaluate Attack, Prioritize Extremes |
| pt-852 | Opening rival, Route 201 | Piplup | Basic, Evaluate Attack, Prioritize Extremes |
| pt-22 | Fisherman Andrew | Six Magikarp | Basic |
| pt-247 | Rival | Starly, Turtwig | Basic, Evaluate Attack, Prioritize Extremes |
| pt-248 | Rival | Starly, Chimchar | Basic, Evaluate Attack, Prioritize Extremes |
| pt-249 | Rival | Starly, Piplup | Basic, Evaluate Attack, Prioritize Extremes |

The three opening rival records are alternatives for one campaign milestone, not three
sequential rival fights. Primary filenames name the **player's** starter; the
party identifies the opponent. All are marked major and given Route 201 location.

`trainer_evidence.py` verifies species, form, types, level, initial HP and PP, moves, ability,
items, AI flags, battle type, personality, nature and calculated stats. Stats are
reconstructed from base stats, source IV scale, zero EVs, and `trainer_data.c`'s
class-count LCRNG draws plus gender modifier. A tampered known record fails with
`SOURCE_MISMATCH`; provenance supplied by a client cannot bypass validation.

`scripts/validate_early_trainers.py` reads a user-supplied copy and records source
hash plus 256-trial results per supported single trainer. Output is
`docs/early-trainer-validation.json`. It uses a stated original player fixture;
it does not claim every such matchup is a legal campaign starter pairing.

## AI modules and probability model

Source revision: `c248fb3f8cc9934ded800e489567c5c0eeee92eb`.

- **Basic:** existing immunity/drop checks plus the +6 Defense cap for Withdraw/
  Harden. Splash receives no invented Basic penalty.
- **Evaluate Attack:** ordinary noncritical maximum damage; subtract 1 from weaker
  damaging moves; +4 for a killing move, with an additional +2 for the Quick Attack
  priority effect. A non-killing quad-effective move gets +2 for byte draws >=80
  (176/256), only if it is not weaker than another learned move. A weaker move
  jumps directly to the -1/return branch, skipping the quad-effectiveness bonus.
  Source-excluded effects remain rejected by move support.
- **Prioritize Extremes:** supported nondamaging effects gain +2 for byte draws
  >=100 (156/256). Ordinary attacks get no bonus. The dataset calls this module
  `Damage Priority`; its meaning is confirmed by the opening rival primary records.

The source compares maximum damage against **all learned slots**, including ones
with no PP. They influence comparison but cannot be selected. Source behavior,
including this unintuitive case, is retained and tested.

`trainer_scores` samples and records each random draw/threshold/delta.
`opponent_distribution` independently integrates all supported score branches and
ties exactly, so player risk evaluation does not mistake a sampled score for the
entire opponent policy. Example: equal initial Pound/Growl scores under Extremes
yield Growl selection probability `156/256 + (100/256)/2 = 206/256`.

## Scoped Expert and Risky modules (2026-10-04)

`platinum-scoped-expert-risky-v3` adds the source's `Expert_StatusDefenseDown`
branch for Tail Whip/Leer. Ordinary attacks (including Quick Attack) and Splash
have no Expert jump-table match and receive no invented adjustment. Expert
Growl/Withdraw/Harden remain rejected with `UNSUPPORTED_AI_EFFECT`, including
depleted slots, because their exact rules need previous-move state.

The [script](https://github.com/pret/pokeplatinum/blob/c248fb3f8cc9934ded800e489567c5c0eeee92eb/src/battle/trainer_ai/script.s#L2318)
uses these rules, which take precedence over its nearby explanatory comments:

- If attacker HP is **below** 70%, or defender Defense stage is <= -3, subtract
  2 for byte draws >=50 (206/256). When both apply, only one draw occurs.
- If defender HP is **at or below** 70%, subtract 2 deterministically.
- HP percentages are floored integers before comparison. Thus 22/31 HP counts
  as 70%, triggering the second rule.

With equally scored Pound/Tail Whip and only the random penalty enabled, Tail
Whip is chosen with probability `(50/256)/2 = 25/256`. Combined Expert and
Extremes adjustments are integrated independently, including ties and stacked
Basic penalties. Hand-specified tests cover thresholds, flooring, simultaneous
conditions and exact distributions.

Risky currently has verified **fallthrough** coverage: none of the admitted move
effects appears in `Risky_RiskyEffects`, so it consumes no byte draw and adjusts
no score. This does not claim support for risky effect mechanics. Module/effect
pairs are explicitly gated; extending catalog data cannot enable new effects
silently. Every other module is still unsupported.

`trainer_decision` returns the sampled tie set, selected action and unconditional
action distribution. Software RNG sequences are reproducible but are not cartridge
RNG replays. The currently supported branches use byte-draw probabilities, not a
claim of matching global cartridge PRNG correlations across every subsystem.

## Mechanics added and boundaries

Withdraw/Harden raise the user's Defense by one, capped at +6; accuracy zero in
their data means bypass the hit check. Splash consumes PP and has no battle effect.
Swift Swim and Shed Skin are accepted only in the current weather-free, healthy
status environment. Any nonhealthy input still rejects; no supported move creates
weather or nonvolatile status. This is an explicit conditional scope, not treating
arbitrary unknown abilities as inert.

The engine adds [guarded 2–6-opponent battles](opponent-teams.md).
Expert is limited as described above; other unlisted modules remain unsupported.
General opponent switching, held items,
trainer item use, nonvolatile status and weather remain unsupported. No Gym or
Elite Four battle is claimed supported. The player policy is still a one-turn
heuristic; simulations evaluate its actual performance, not optimal play.

Battle Armor/Shell Armor suppress critical hits without skipping the critical
draw; Sniper raises the critical multiplier from 2 to 3. These are sourced from
`BattleSystem_CalcCriticalMulti` and tested in both sampled turns and exact
outcome distributions. No Mold Breaker, enhanced critical-rate stages, or critical
item support is implied.
