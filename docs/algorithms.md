# Algorithms and uncertainty

## Trainer policy

Enumerate PP-legal moves (or Struggle); initialize score 100. Basic subtracts 10
for a type-immune ordinary attack or a blocked/useless supported stat change.
Evaluate Attack compares maximum damage, rewards predicted KOs and has a randomized
quadruple-effectiveness bonus. Prioritize Extremes randomly rewards supported
nondamaging moves. Apply only the trainer's enabled modules, then choose uniformly
among maximum-score actions. Traces include sampled rule draws; player evaluation
uses the exact marginal action distribution. See [AI coverage](ai-coverage.md) for
thresholds and source evidence. Unsupported modules never receive a fallback.

## Player policy

For each legal move/switch, enumerate base accuracy, sixteen damage rolls and two
critical branches. Estimate active faint risk, incoming damage, outgoing damage
and immediate KO probability. Account for priority, speed ties and a KO preventing
the slower combatant from attacking. Rank by faint risk, immediate KO, damage and incoming
damage. This is transparent **one-turn evaluation**, not full expectimax. It does
not yet value setup, damage reduction later in the same turn, recoil survival in
the heuristic, future campaign roles or correlated multi-turn branches. The actual
runner applies supported mechanics; published battle probabilities measure this
implemented policy, including its weaknesses. Non-progressing policies can censor.

## Battle runner

Both actions are chosen from the same state. Order uses switch priority, move
priority, modified speed and a random tie. Execute sequentially; a fainted actor
cannot act. Decrement PP before hit checks. Apply damage or stat effect, faint,
and Struggle recoil. Select a living replacement between turns, without consuming
the next turn. Terminate on defeat or fail the analysis at the turn cap.

## Monte Carlo

Trial seed `i` is the first eight bytes of SHA-256 of
`platinum-v1:{base_seed}:{i}`, interpreted big-endian. Engine version, input hash,
catalog version and policy version accompany each result. Runtime is intentionally
not deterministic. Damage/accuracy/critical/tie draws use a per-trial Python RNG.

Metrics: overall and deathless wins, wipes, expected deaths, individual survival,
first faint per trial grouped by member, move and critical hit, and up to three example trace tails. Proportions receive two-sided 95% Wilson
intervals. Expected deaths receives a sample standard error (null for n=1). Counts
are never inferred from rounded percentages. A censored battle invalidates the
request rather than becoming an invented loss or excluded sample.

## Team search

Filter living, reviewed, supported, under-cap candidates. Sort by a simple sum of
HP/attack/special attack/speed; retain at most twelve. Enumerate team combinations
and leads up to `max_candidates` (at most 32), with equal trial budgets and shared
seeds. Rank lexicographically: wipe, deathless win, win, expected deaths. This is
a bounded initial search, not successive halving or a proof of global optimality.
The early cutoff can favor earlier combinations. There is no cache with an
incomplete key. Results disclose excluded/shortlisted Pokemon and noisy rankings.
Worst-case simulation work is candidates × trials × turn cap × legal actions.

## Campaign, counterfactual and encounters

Choose one to five trainers. Conditional mode evaluates each matchup independently
from the saved roster and searches teams afresh. Consecutive mode samples complete
paths. The same eligible party starts each path in roster order. Survivors keep HP
and PP, stages reset, and a wipe stops that path. There are no heals, box swaps or
level gains. Each row shows how many paths reached and cleared that battle. The
cumulative probability divides clears by all trials. This avoids multiplying
independent win rates after the party has changed.

The three opening rivals are alternatives for one milestone. Automatic story
progression and late-game boss coverage remain outside the current catalog.

Loss counterfactuals compare current recommendations with one living member marked
dead. They are explicitly labeled and cannot revive a previously dead member.

Encounter value is expected marginal deathless-win improvement against a selected
trainer, conditional on successful capture at the supplied stats/level/moves. Each
route's probabilities must sum to one. Consumed routes are excluded. Optional
species duplicate clause removes owned species and renormalizes as an unlimited
reroll assumption. Evolution-family clauses, capture failure, route-order and
automatic progression detection are not modeled. At most five routes/twenty slots.

See [measured benchmark](benchmark.json). These timings describe a small synthetic
battle, not a claim about an Elite Four or full-campaign workload.
