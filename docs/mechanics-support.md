# Mechanics and trainer support

`GET /api/v1/support` and `platinum support` expose the runtime registry. The importer
produces a report covering every input row. These documents do not override runtime
checks. Full simulations run preflight. The isolated preview checks both combatants.

| Component | Status | Evidence / boundary |
|---|---|---|
| Physical/special ordinary damage | Supported subset | hand calculation, seeded regression; no weather/items/status |
| Critical hits and stages | Supported subset | ordinary 1/16, x2 (Sniper x3); Armor prevents crits; stage handling tested |
| STAB/type chart | Supported subset | integer rounding, immunities, dual typing; Gen IV Steel resists Ghost/Dark |
| Move accuracy | Supported subset | base accuracy only, no accuracy/evasion stages |
| Tackle/Pound/Scratch/Quick Attack | Supported | Gen IV powers; priority for Quick Attack |
| Wing Attack/Peck/Water Gun/Vine Whip | Supported | ordinary damage, relevant pinch abilities |
| Extended practice moves | Supported subset | Includes Surf, Earthquake, Brick Break, X-Scissor, Seed Bomb, Aqua Jet and Swift. No semi-invulnerable turns or screens. Expert AI rejects unverified effects. |
| Growl/Tail Whip/Leer | Supported | capped -6 stages; prevention abilities |
| Withdraw/Harden/Splash | Supported | self-defense +1 capped at +6; Splash consumes PP without an effect |
| PP and Struggle | Supported subset | PP depletion; typeless 50 power; quarter max-HP recoil |
| Player switching | Supported subset | stage reset, attack targets new active, forced replacement |
| Trainer switching/replacement | Restricted | 2–6 opponents when voluntary switching is ruled out for all player/opponent members; source post-KO selection with byte overflow |
| Trainer items / all held items | Unsupported | reject |
| Nonvolatile status | Unsupported | all non-healthy states rejected |
| Weather/field/volatile effects | Unsupported | unavailable in input schema; unknown fields rejected |
| Basic trainer AI | Partial, gated | only listed effects/abilities; no arbitrary fallback |
| Evaluate Attack / Prioritize Extremes | Partial, gated | damage comparison, KO and random bonuses for supported effects |
| Expert | Partial, gated | Defense-lowering rules, ordinary attack/Splash fallthrough; other stat branches reject |
| Risky | Partial, gated | verified fallthrough for current admitted effects; risky mechanics not implemented |
| Other AI modules | Unsupported | reject flags |
| Raw saves | Partial | source-derived coherent-block extractor; synthetic fixtures only |

Abilities accepted: Keen Eye, Run Away, Pickup, Overgrow, Blaze, Torrent,
Hyper Cutter, Clear Body, White Smoke, Soundproof, Swift Swim, Shed Skin, Battle Armor,
Shell Armor, Sniper, Sand Veil, Rock Head, Inner Focus, Sturdy, Guts, Damp and Natural Cure. Their relevant effects are
covered only in this restricted move/status environment. Intimidate, Simple and
every unlisted ability fail closed. No assumption of a neutral unknown ability.

## Dataset coverage measured locally

Of 928 rows, 200 are marked unused. Of 17 normalized teams, 16 matched the pinned
construction checks. **Ten pass trainer-only checks**. The six single opponents
are `pt-1`, `pt-2`, `pt-10` and the three opening rival variants `pt-850` to
`pt-852`. The two-member rivals `pt-247` to `pt-249` and Fisherman Andrew
(`pt-22`, six Magikarp) also require [matchup checks](opponent-teams.md).
See [trainer evidence](ai-coverage.md) and the locally generated coverage report
for the distinction between a matched record and a supported matchup.

Supported means that the supplied state fits this engine's implemented subset.
It does not establish species/move acquisition legality, correctness of imported
trainer stat generation outside the 16 checked teams, or cartridge-perfect behavior. User-reviewed observed
types/stats/learned moves are authoritative inputs. RNG streams reproduce this
software, not a cartridge save's RNG state. Sampling intervals do not measure
these model uncertainties.

## Failure behavior

- Dead, fainted, unreviewed, over-cap candidates cannot enter legal team results.
- Unknown flags/effects/status/items yield stable `UNSUPPORTED_*` errors.
- Turn-limit censoring and budget exhaustion return errors without probabilities.
- Search may exclude unsupported roster members, listing their IDs explicitly.
- Save records always require review; eggs/unknown fields do not enter battle models.
- Joint campaign estimates require consecutive mode with a fixed starting party.
## Practice battles

The bundled practice opponents stay in until fainting. This explicit rule lets
the demos include super-effective attacks. Imported trainers retain the
voluntary switching checks. Only an exact bundled practice fixture qualifies.
Thief deals ordinary damage in this item-free subset. Iron Defense raises
Defense by two stages up to the usual cap.
