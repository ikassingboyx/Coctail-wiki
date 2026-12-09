import { createHash } from "node:crypto";
import { readdir, readFile } from "node:fs/promises";

import { IngredientIndex } from "./ingredientSearch.js";
import { cocktailsDir, loadIngredientNames, loadIngredientRegistry, slugify } from "./recipes.js";

export type CocktailIngredient = {
  name: string;
  amount: string;
  /**
   * The registered ingredient's slug: its picture is /svg/ingredients/<slug>/<slug>.svg. The name keeps the
   * recipe's own wording ("Cherry Liqueur (Cherry Heering)"), the slug follows the alias ("cherry-heering").
   */
  slug: string;
};

export type Cocktail = {
  id: string;
  name: string;
  slug: string;
  difficulty?: string;
  preparationMethod?: string;
  glassware?: string;
  garnish?: string;
  ingredients?: CocktailIngredient[];
  steps?: string[];
  tags?: string[];
};

type Entry = { cocktail: Cocktail; etag: string };

type Snapshot = {
  list: { count: number; cocktails: Cocktail[] };
  listEtag: string;
  /** Looked up by slug and by id. */
  byKey: Map<string, Entry>;
  /** Ingredient search over the same recipes (src/ingredientSearch.ts). */
  ingredients: IngredientIndex;
};

function etagOf(value: unknown): string {
  return `"${createHash("sha1").update(JSON.stringify(value)).digest("base64url")}"`;
}

async function readAll(): Promise<Cocktail[]> {
  const entries = await readdir(cocktailsDir, { withFileTypes: true });
  const registeredName = await loadIngredientNames();

  const files = entries
    .filter((entry) => entry.isFile() && entry.name.endsWith(".json"))
    .sort((left, right) => left.name.localeCompare(right.name));

  return Promise.all(
    files.map(async (entry) => {
      const fileContents = await readFile(new URL(entry.name, cocktailsDir), "utf8");
      const cocktail = JSON.parse(fileContents) as Partial<Cocktail>;
      const fallbackSlug = entry.name.replace(/\.json$/, "");

      return {
        id: cocktail.id ?? cocktail.slug ?? fallbackSlug,
        name: cocktail.name ?? "Unnamed cocktail",
        slug: cocktail.slug ?? fallbackSlug,
        difficulty: cocktail.difficulty,
        preparationMethod: cocktail.preparationMethod,
        glassware: cocktail.glassware,
        garnish: cocktail.garnish,
        ingredients: (cocktail.ingredients ?? []).map(({ name, amount }) => ({
          name,
          amount,
          slug: slugify(registeredName(name)),
        })),
        steps: cocktail.steps ?? [],
        tags: cocktail.tags ?? [],
      } satisfies Cocktail;
    }),
  );
}

/**
 * In-memory copy of data/recipes/cocktails/ (ingredient slugs through loadIngredientNames(), the pipeline's rule).
 * Files are read once at startup and again only when
 * reload() is called (after the admin POST saves a recipe). Editing a JSON file by hand needs an
 * API restart to show up.
 */
class CocktailStore {
  private snapshot: Snapshot | null = null;

  async reload(): Promise<void> {
    const [cocktails, registry] = await Promise.all([readAll(), loadIngredientRegistry()]);
    const list = { count: cocktails.length, cocktails };
    const byKey = new Map<string, Entry>();
    for (const cocktail of cocktails) {
      const entry = { cocktail, etag: etagOf(cocktail) };
      byKey.set(cocktail.slug, entry);
      byKey.set(cocktail.id, entry);
    }
    this.snapshot = { list, listEtag: etagOf(list), byKey, ingredients: new IngredientIndex(cocktails, registry) };
  }

  private get current(): Snapshot {
    if (!this.snapshot) throw new Error("CocktailStore used before reload()");
    return this.snapshot;
  }

  list() {
    return { body: this.current.list, etag: this.current.listEtag };
  }

  /** Ingredient search; rebuilt with the recipes on reload(). */
  get ingredients(): IngredientIndex {
    return this.current.ingredients;
  }

  /** O(1) lookup by slug or id. */
  get(key: string): Entry | undefined {
    return this.current.byKey.get(key);
  }

  hasId(id: string): boolean {
    return this.current.list.cocktails.some((cocktail) => cocktail.id === id);
  }
}

export const cocktailStore = new CocktailStore();
