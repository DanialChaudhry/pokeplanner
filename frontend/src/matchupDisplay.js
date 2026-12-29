// Convert API damage endpoints into the surviving HP interval and bar widths.
export function remainingHealth(hp, maxHp, rolls) {
  const current = Number.isInteger(hp) && hp >= 1 && hp <= maxHp ? hp : 0;
  const minimum = Math.max(0, current - (rolls?.at(-1) ?? 0));
  const maximum = Math.max(0, current - (rolls?.[0] ?? 0));

  return {
    projected: Boolean(current && rolls?.length),
    minimum,
    maximum,
    minimumWidth: (100 * minimum) / maxHp,
    rangeWidth: (100 * (maximum - minimum)) / maxHp,
  };
}
