"""Reproduce the paired demo results without a database or external files."""

from platinum.demos import DEMO_BUDGET, SCENARIOS
from platinum.simulation import simulate


def main() -> None:
    """Print the same seeded opening comparisons across all practice scenarios."""
    print(f"{DEMO_BUDGET.trials} paired trials per opening, base seed {DEMO_BUDGET.seed}")
    print("Scenario | Opening | Win | Deathless | Mean losses")
    for index, scenario in enumerate(SCENARIOS):
        rival = scenario.trainer(index)
        for label, team, action in scenario.choices():
            result = simulate(team, rival, DEMO_BUDGET, action)
            print(
                f"{scenario.title} | {label} | {result['win_probability']:.1%} | "
                f"{result['deathless_win_probability']:.1%} | {result['expected_deaths']:.2f}",
                flush=True,
            )


if __name__ == "__main__":
    main()
