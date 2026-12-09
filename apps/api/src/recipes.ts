import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";

import { z } from "zod";

/** data/recipes/cocktails/ — one JSON file per cocktail, named <slug>.json. */
export const cocktailsDir = new URL("../../../data/recipes/cocktails/", import.meta.url);

const SLUG_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

const text = z.string().trim().min(1);

/** Shape of a recipe file (same keys and order as the existing files in data/recipes/cocktails/). */
export const newCocktailSchema = z.strictObject({
  id: z.uuid().optional(),
  name: text.max(120),
  slug: z.string().regex(SLUG_RE, "slug must be lowercase letters, digits and single hyphens").max(120).optional(),
  difficulty: z.enum(["easy", "medium", "hard"]),
  preparationMethod: z.enum(["build", "shake", "stir", "blend", "muddle", "layer"]),
  glassware: text.max(80),
  garnish: text.max(200).nullable().default(null),
  ingredients: z
    .array(z.strictObject({ name: text.max(120), amount: text.max(60) }))
    .min(1, "a recipe needs at least one ingredient"),
  steps: z.array(text.max(500)).min(1, "a recipe needs at least one step"),
  tags: z.array(text.max(40)).default([]),
});

export type NewCocktail = z.infer<typeof newCocktailSchema>;

const EXTRA: Record<string, string> = { ł: "l", Ł: "L", ø: "o", Ø: "O", æ: "ae", Æ: "AE", ß: "ss", œ: "oe", Œ: "OE", đ: "d", Đ: "D" };

/** Same rule as scripts/pipeline/check_new.py and assets/SVGSPEC.md section 1. */
export function slugify(name: string): string {
  return [...name]
    .map((c) => EXTRA[c] ?? c)
    .join("")
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

/** Cocktail slugs spell out "&" ("Army & Navy" -> army-and-navy); otherwise the same as slugify(). */
export function cocktailSlug(name: string): string {
  return slugify(name.replace(/&/g, " and "));
}

/** RFC 4122 UUID v5. */
function uuidV5(name: string, namespace: string): string {
  const ns = Buffer.from(namespace.replace(/-/g, ""), "hex");
  const hash = createHash("sha1").update(Buffer.concat([ns, Buffer.from(name, "utf8")])).digest();
  hash[6] = (hash[6] & 0x0f) | 0x50;
  hash[8] = (hash[8] & 0x3f) | 0x80;
  const h = hash.subarray(0, 16).toString("hex");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20, 32)}`;
}

const NAMESPACE_URL = "6ba7b811-9dad-11d1-80b4-00c04fd430c8";

/** Existing recipe ids are uuid5(NAMESPACE_URL, "cocktail:<slug>"). */
export function cocktailId(slug: string): string {
  return uuidV5(`cocktail:${slug}`, NAMESPACE_URL);
}

const ingredientsFile = new URL("../../../data/ingredients/ingredients.json", import.meta.url);
const aliasesFile = new URL("../../../data/ingredients/aliases.json", import.meta.url);

async function readJson<T>(url: URL, fallback: T): Promise<T> {
  try {
    return JSON.parse(await readFile(url, "utf8")) as T;
  } catch {
    return fallback;
  }
}

/**
 * Recipe wording -> registered ingredient name. Same rule as name_resolver() in scripts/pipeline/check_new.py:
 * 1. data/ingredients/aliases.json, by exact wording, then ignoring case, accents and punctuation
 *    ("Fresh Lime Juice" -> "Lime Juice"); 2. the registered name with the same slug ("maraschino liqueur" ->
 * "Maraschino Liqueur"); 3. otherwise the wording itself (a new ingredient for the pipeline to register).
 * Aliases that stand for several ingredients (a list) are left as written: splitting the amount is a person's call.
 * Read from disk on every call, so a new alias or ingredient counts at once.
 */
export async function loadIngredientNames(): Promise<(wording: string) => string> {
  const names = await readJson<string[]>(ingredientsFile, []);
  const aliases = await readJson<Record<string, string | string[]>>(aliasesFile, {});
  const bySlug = new Map(names.map((name) => [slugify(name), name]));
  const aliasBySlug = new Map(Object.entries(aliases).map(([wording, target]) => [slugify(wording), target]));
  return (wording) => {
    const target = Object.hasOwn(aliases, wording) ? aliases[wording] : (aliasBySlug.get(slugify(wording)) ?? wording);
    if (Array.isArray(target)) return wording;
    return bySlug.get(slugify(target)) ?? target;
  };
}

const familiesFile = new URL("../../../data/ingredients/families.json", import.meta.url);

/** One entry of data/ingredients/families.json ("Rum": every rum, for search). */
export type IngredientFamily = { synonyms?: string[]; match?: string[]; include?: string[]; exclude?: string[] };

export type IngredientRegistry = {
  /** data/ingredients/ingredients.json */
  names: string[];
  /** data/ingredients/aliases.json */
  aliases: Record<string, string | string[]>;
  /** data/ingredients/families.json, without the "_comment" key. */
  families: Record<string, IngredientFamily>;
  /**
   * Recipe wording -> the registered names it stands for: one name, or several for a list alias
   * ("Orange, Lemon and Apple"). Same rule as loadIngredientNames(); unknown wording comes back as itself.
   */
  targets: (wording: string) => string[];
};

/** Everything search needs to know about ingredient names, read from disk. */
export async function loadIngredientRegistry(): Promise<IngredientRegistry> {
  const names = await readJson<string[]>(ingredientsFile, []);
  const aliases = await readJson<Record<string, string | string[]>>(aliasesFile, {});
  const families = Object.fromEntries(
    Object.entries(await readJson<Record<string, unknown>>(familiesFile, {})).filter(([key]) => !key.startsWith("_")),
  ) as Record<string, IngredientFamily>;
  const bySlug = new Map(names.map((name) => [slugify(name), name]));
  const aliasBySlug = new Map(Object.entries(aliases).map(([wording, target]) => [slugify(wording), target]));
  const targets = (wording: string) => {
    const target = Object.hasOwn(aliases, wording) ? aliases[wording] : (aliasBySlug.get(slugify(wording)) ?? wording);
    return (Array.isArray(target) ? target : [target]).map((name) => bySlug.get(slugify(name)) ?? name);
  };
  return { names, aliases, families, targets };
}

export class RecipeExistsError extends Error {}

/**
 * Writes data/recipes/cocktails/<slug>.json with every ingredient under its registered name (loadIngredientNames),
 * so the recipe, its pictures and its animation all use one name. Unknown ingredients are kept as written; the
 * pipeline registers them. Fails with RecipeExistsError when the file already exists (the "wx" flag makes the
 * existence check and the write one atomic step).
 */
export async function saveCocktail(input: NewCocktail): Promise<NewCocktail & { id: string; slug: string }> {
  const slug = input.slug ?? cocktailSlug(input.name);
  if (!SLUG_RE.test(slug)) {
    throw new z.ZodError([{ code: "custom", path: ["name"], message: "name must contain letters or digits", input: input.name }]);
  }
  const registeredName = await loadIngredientNames();
  const recipe = {
    id: input.id ?? cocktailId(slug),
    name: input.name,
    slug,
    difficulty: input.difficulty,
    preparationMethod: input.preparationMethod,
    glassware: input.glassware,
    garnish: input.garnish,
    ingredients: input.ingredients.map((ingredient) => ({ ...ingredient, name: registeredName(ingredient.name) })),
    steps: input.steps,
    tags: input.tags,
  };
  try {
    await writeFile(new URL(`${slug}.json`, cocktailsDir), JSON.stringify(recipe, null, 2), { encoding: "utf8", flag: "wx" });
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "EEXIST") {
      throw new RecipeExistsError(slug);
    }
    throw error;
  }
  return recipe;
}
