export const STAT_FIELDS = [
  "hp",
  "attack",
  "defense",
  "special_attack",
  "special_defense",
  "speed",
];
export const TYPES = [
  "normal",
  "fire",
  "water",
  "electric",
  "grass",
  "ice",
  "fighting",
  "poison",
  "ground",
  "flying",
  "psychic",
  "bug",
  "rock",
  "ghost",
  "dragon",
  "dark",
  "steel",
];

export const RULESET = "platinum-gen4-singles-v1";

// Create an unsaved run with independent roster and encounter lists.
export const blankRun = () => ({
  id: "",
  revision: 1,
  reviewed: false,
  roster: [],
  level_cap: 100,
  duplicate_clause: false,
  consumed_encounters: [],
  completed_trainers: [],
  ruleset: RULESET,
});

// Give each manual entry a stable identity before the user selects a species.
export const blankPokemon = () => ({
  id: `member-${crypto.randomUUID().slice(0, 8)}`,
  species_id: "",
  form: 0,
  nickname: "",
  level: "",
  types: [],
  stats: Object.fromEntries(STAT_FIELDS.map((k) => [k, ""])),
  hp: "",
  ability: null,
  held_item: null,
  moves: [],
  status: "healthy",
  location: "party",
  encounter: null,
  stages: {
    attack: 0,
    defense: 0,
    special_attack: 0,
    special_defense: 0,
    speed: 0,
  },
  provenance: "manual-observed-stats",
});

// Remove blank rows and surrounding whitespace from multiline run fields.
export const cleanLines = (value) => value.map((s) => s.trim()).filter(Boolean);

// List living party and box members within the run's level cap.
export const living = (run) =>
  run.roster.filter(
    (p) =>
      p.hp > 0 &&
      ["party", "box"].includes(p.location) &&
      p.level <= run.level_cap,
  );

// Prefer the member's nickname and fall back to its species name or numeric ID.
export const displayName = (p, metadata) =>
  p.nickname ||
  metadata?.species.find((s) => s.id === p.species_id)?.name ||
  `Species ${p.species_id}`;

// Format a probability while keeping a missing estimate distinct from zero.
export const pct = (v) =>
  typeof v === "number" ? `${(100 * v).toFixed(1)}%` : "Unavailable";

// Collect form errors before submitting the member for server validation.
export function validatePokemon(p) {
  const errors = [];
  if (!["party", "box", "dead"].includes(p.location))
    errors.push("Choose a party, box or dead location.");
  if (!/^[A-Za-z0-9_.:-]{1,80}$/.test(p.id))
    errors.push(
      "Use a member ID containing letters, numbers, dots, colons, underscores or hyphens.",
    );
  if (!Number.isInteger(p.species_id) || p.species_id < 1 || p.species_id > 493)
    errors.push("Choose a species.");
  if (!Number.isInteger(p.level) || p.level < 1 || p.level > 100)
    errors.push("Enter a level from 1 to 100.");
  if (p.types.length < 1 || new Set(p.types).size !== p.types.length)
    errors.push("Choose one or two different types.");

  for (const k of STAT_FIELDS)
    if (!Number.isInteger(p.stats?.[k]) || p.stats[k] < 1 || p.stats[k] > 999)
      errors.push(`Enter observed ${k.replaceAll("_", " ")} from 1 to 999.`);
  if (!Number.isInteger(p.hp) || p.hp < 0 || p.hp > p.stats?.hp)
    errors.push("Current HP must be between zero and maximum HP.");
  if (p.location === "dead" && p.hp !== 0)
    errors.push("A dead member must have zero current HP.");

  if (!p.moves.length || p.moves.length > 4)
    errors.push("Enter one to four moves.");
  if (new Set(p.moves.map((m) => m.move)).size !== p.moves.length)
    errors.push("Moves must be different.");
  for (const m of p.moves)
    if (!m.move || !Number.isInteger(m.pp) || m.pp < 0 || m.pp > 64)
      errors.push("Each move needs an identifier and PP from zero to 64.");

  return errors;
}

// Prepare editable save suggestions and leave roster placement for review.
export function reviewPokemon(suggested) {
  // Box records can lack current HP and status. Leave unknowns blank so the
  // reviewer can distinguish missing data from a fainted or healthy member.
  return {
    ...suggested,
    level: suggested.level ?? "",
    hp: suggested.hp ?? "",
    types: suggested.types || [],
    stats:
      suggested.stats || Object.fromEntries(STAT_FIELDS.map((k) => [k, ""])),
    status: suggested.status || "",
    location: "unreviewed",
    stages: {
      attack: 0,
      defense: 0,
      special_attack: 0,
      special_defense: 0,
      speed: 0,
    },
  };
}
