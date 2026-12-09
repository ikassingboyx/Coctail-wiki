import type { Cocktail } from "./cocktailStore.js";
import { type IngredientRegistry, slugify } from "./recipes.js";

/**
 * Ingredient search: what a user can type ("simple siroup", "rum", "orange juice") -> the ingredients it
 * means -> the cocktails that use them.
 *
 * A search term is either one registered ingredient ("Orange Juice") or a family from
 * data/ingredients/families.json ("Rum": White Rum, Dark Rum, Aged Rum…). Recipe wordings go through
 * data/ingredients/aliases.json first, so "Fresh Orange Juice" in a recipe counts as Orange Juice.
 */

export type TermKind = "ingredient" | "family";

export type IngredientTerm = {
  /** URL id: the ingredient's or family's slug ("orange-juice", "rum"). */
  id: string;
  name: string;
  kind: TermKind;
  /** Registered names the term covers (a family's members; an ingredient's own name). */
  members: string[];
  /** How many cocktails use at least one member. */
  cocktailCount: number;
  /** Ingredient slug whose picture stands for the term (/svg/ingredients/<slug>/<slug>.svg): a family shows its most used member. */
  picture: string;
};

type Term = IngredientTerm & {
  memberSlugs: Set<string>;
  /** Wordings people may type for it: its name, synonyms, alias wordings. */
  keys: { text: string; folded: string; words: string[] }[];
};

export type MatchType = "exact" | "prefix" | "word" | "contains" | "fuzzy";

export type Suggestion = IngredientTerm & {
  /** The wording that matched, when it is not the name ("Simple Syrup" for Sugar Syrup). */
  matched?: string;
  matchType: MatchType;
};

export type Resolution =
  | { input: string; term: IngredientTerm; matchType: MatchType; matched?: string }
  | { input: string; term: null; suggestions: Suggestion[] };

export type CocktailSummary = {
  id: string;
  name: string;
  slug: string;
  difficulty?: string;
  preparationMethod?: string;
  glassware?: string;
  ingredientCount: number;
  ingredients: { name: string; amount: string; slug: string }[];
};

export type PantryMatch = CocktailSummary & {
  /** Ids of the given terms this drink uses. */
  matched: string[];
  /** Recipe lines not covered by the given ingredients. */
  missing: string[];
  missingCount: number;
  /** Covered recipe lines / all recipe lines, 0–1. */
  matchScore: number;
};

/** Lowercase words without accents or punctuation: "Crème de Mûre" -> "creme de mure", "Sweet & Sour" -> "sweet and sour". */
export function fold(text: string): string {
  return slugify(text.replace(/&/g, " and ")).replace(/-/g, " ");
}

/** Optimal-string-alignment distance (a swap of two neighbours counts as one edit), stopping early past `max`. */
function editDistance(a: string, b: string, max: number): number {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let prev2: number[] = [];
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const row = [i];
    let rowMin = i;
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      let value = Math.min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) value = Math.min(value, prev2[j - 2] + 1);
      row.push(value);
      rowMin = Math.min(rowMin, value);
    }
    if (rowMin > max) return max + 1;
    prev2 = prev;
    prev = row;
  }
  return prev[b.length];
}

/** Typos allowed in a word of this length: none up to 3 letters, one up to 5, then two. */
const typosAllowed = (length: number) => (length <= 3 ? 0 : length <= 5 ? 1 : 2);

const SCORE: Record<Exclude<MatchType, "fuzzy">, number> = { exact: 0, prefix: 1, word: 2, contains: 3 };

/** How well `query` (folded) matches one key; lower is better, null for no match. */
function scoreKey(query: string, queryWords: string[], key: Term["keys"][number]): { score: number; type: MatchType } | null {
  if (key.folded === query) return { score: SCORE.exact, type: "exact" };
  if (key.folded.startsWith(query)) return { score: SCORE.prefix, type: "prefix" };
  if (key.folded.includes(` ${query}`)) return { score: SCORE.word, type: "word" };
  if (query.length >= 3 && key.folded.includes(query)) return { score: SCORE.contains, type: "contains" };

  // Typos: every typed word is close to a different word of the key ("simple siroup" ~ "simple syrup"); the last
  // typed word may also be the start of one, since the user may still be typing ("minit sy" ~ "mint syrup").
  let typos = 0;
  const used = new Set<number>();
  for (const [w, word] of queryWords.entries()) {
    const last = w === queryWords.length - 1;
    let best = -1;
    let bestDistance = Infinity;
    for (const [k, keyWord] of key.words.entries()) {
      if (used.has(k)) continue;
      const allowed = typosAllowed(word.length);
      const distance =
        word === keyWord || (last && word.length >= 2 && keyWord.startsWith(word))
          ? 0
          : allowed === 0
            ? Infinity
            : Math.min(
                editDistance(word, keyWord, allowed),
                last && keyWord.length > word.length ? editDistance(word, keyWord.slice(0, word.length), allowed) : Infinity,
              );
      if (distance <= allowed && distance < bestDistance) {
        best = k;
        bestDistance = distance;
      }
    }
    if (best === -1) return null;
    used.add(best);
    typos += bestDistance;
  }
  if (typos === 0 && queryWords.length > 1) return { score: SCORE.contains, type: "contains" };
  return { score: 4 + typos, type: "fuzzy" };
}

function publicTerm(term: Term): IngredientTerm {
  const { id, name, kind, members, cocktailCount, picture } = term;
  return { id, name, kind, members, cocktailCount, picture };
}

/** One recipe line, resolved: the ingredient slugs it stands for. */
type Line = { name: string; amount: string; slug: string; slugs: string[] };
type Indexed = { cocktail: Cocktail; lines: Line[]; slugs: Set<string> };

function summary({ cocktail }: Indexed): CocktailSummary {
  const ingredients = (cocktail.ingredients ?? []).map(({ name, amount, slug }) => ({ name, amount, slug }));
  return {
    id: cocktail.id,
    name: cocktail.name,
    slug: cocktail.slug,
    difficulty: cocktail.difficulty,
    preparationMethod: cocktail.preparationMethod,
    glassware: cocktail.glassware,
    ingredientCount: ingredients.length,
    ingredients,
  };
}

const byName = (a: { name: string }, b: { name: string }) => a.name.localeCompare(b.name);

export class IngredientIndex {
  private readonly terms: Term[];
  private readonly byKey = new Map<string, Term>();
  private readonly drinks: Indexed[];

  constructor(cocktails: Cocktail[], registry: IngredientRegistry) {
    // Every ingredient slug in use or registered, with its display name.
    const nameBySlug = new Map<string, string>();
    for (const name of registry.names) nameBySlug.set(slugify(name), name);

    this.drinks = cocktails.map((cocktail) => {
      const lines = (cocktail.ingredients ?? []).map(({ name, amount, slug }) => {
        const targets = registry.targets(name);
        for (const target of targets) if (!nameBySlug.has(slugify(target))) nameBySlug.set(slugify(target), target);
        return { name, amount, slug, slugs: targets.map(slugify) };
      });
      return { cocktail, lines, slugs: new Set(lines.flatMap((line) => line.slugs)) };
    });

    // Alias wordings people may type, per registered slug ("Fresh Lime Juice" for lime-juice).
    const aliasesBySlug = new Map<string, string[]>();
    for (const [wording, target] of Object.entries(registry.aliases)) {
      if (Array.isArray(target)) continue;
      const slug = slugify(registry.targets(wording)[0]);
      aliasesBySlug.set(slug, [...(aliasesBySlug.get(slug) ?? []), wording]);
    }

    const allNames = [...nameBySlug.values()];
    const absorbed = new Set<string>();
    const terms: Omit<Term, "cocktailCount" | "picture">[] = [];

    for (const [familyName, family] of Object.entries(registry.families)) {
      const id = slugify(familyName);
      const ownNames = [familyName, ...(family.synonyms ?? [])];
      const phrases = (family.match ?? []).map(fold);
      const excluded = new Set((family.exclude ?? []).map(slugify));
      const members = new Set<string>();
      for (const name of allNames) {
        const folded = ` ${fold(name)} `;
        if (phrases.some((phrase) => folded.includes(` ${phrase} `))) members.add(name);
      }
      for (const name of [...(family.include ?? []), ...ownNames]) {
        const known = nameBySlug.get(slugify(name));
        if (known) members.add(known);
      }
      const memberNames = [...members].filter((name) => !excluded.has(slugify(name))).sort((a, b) => a.localeCompare(b));
      // A family of one adds nothing ("Lime" while only Lime Juice is registered): leave the ingredient as it is.
      if (memberNames.length < 2) continue;
      // "Gin" the ingredient is searched as Gin the family, which also covers Old Tom Gin.
      const ownSlugs = ownNames.map(slugify).filter((slug) => nameBySlug.has(slug));
      for (const slug of ownSlugs) absorbed.add(slug);
      terms.push({
        id,
        name: familyName,
        kind: "family",
        members: memberNames,
        memberSlugs: new Set(memberNames.map(slugify)),
        keys: [...ownNames, ...ownSlugs.flatMap((slug) => aliasesBySlug.get(slug) ?? [])].map(toKey),
      });
    }

    for (const [slug, name] of nameBySlug) {
      if (absorbed.has(slug)) continue;
      terms.push({
        id: slug,
        name,
        kind: "ingredient",
        members: [name],
        memberSlugs: new Set([slug]),
        keys: [name, ...(aliasesBySlug.get(slug) ?? [])].map(toKey),
      });
    }

    const usage = new Map<string, number>();
    for (const drink of this.drinks) for (const slug of drink.slugs) usage.set(slug, (usage.get(slug) ?? 0) + 1);

    this.terms = terms
      .map((term) => ({
        ...term,
        cocktailCount: this.drinks.filter((drink) => [...term.memberSlugs].some((slug) => drink.slugs.has(slug))).length,
        picture: term.memberSlugs.has(term.id)
          ? term.id
          : [...term.memberSlugs].sort((a, b) => (usage.get(b) ?? 0) - (usage.get(a) ?? 0))[0],
      }))
      .sort(byName);

    // Exact lookup by id, name, synonym or alias wording. Families come first, so they keep a shared key.
    for (const term of [...this.terms].sort((a, b) => (a.kind === b.kind ? 0 : a.kind === "family" ? -1 : 1))) {
      for (const key of [term.id.replace(/-/g, " "), ...term.keys.map((k) => k.folded)]) {
        if (!this.byKey.has(key)) this.byKey.set(key, term);
      }
    }
  }

  /** Every ingredient and family that at least one cocktail uses, A–Z. */
  list(): IngredientTerm[] {
    return this.terms.filter((term) => term.cocktailCount > 0).map(publicTerm);
  }

  /**
   * Search hints for what the user has typed so far, best first: exact, start of the name, start of a word,
   * anywhere in the name, then close spellings ("siroup" -> syrup). Ties go to the more used ingredient.
   */
  suggest(input: string, limit = 8): Suggestion[] {
    const query = fold(input);
    if (!query) return [];
    const words = query.split(" ");
    const ranked: { term: Term; score: number; type: MatchType; matched: string }[] = [];
    for (const term of this.terms) {
      if (term.cocktailCount === 0) continue;
      let best: { score: number; type: MatchType; matched: string } | null = null;
      for (const key of term.keys) {
        const hit = scoreKey(query, words, key);
        if (hit && (!best || hit.score < best.score)) best = { ...hit, matched: key.text };
      }
      if (best) ranked.push({ term, ...best });
    }
    ranked.sort(
      (a, b) =>
        a.score - b.score ||
        (a.term.kind === b.term.kind ? 0 : a.term.kind === "family" ? -1 : 1) ||
        b.term.cocktailCount - a.term.cocktailCount ||
        byName(a.term, b.term),
    );
    return ranked.slice(0, limit).map(({ term, type, matched }) => ({
      ...publicTerm(term),
      matchType: type,
      ...(matched !== term.name ? { matched } : {}),
    }));
  }

  /**
   * What the user typed -> one term. Exact names, ids, synonyms and alias wordings win; otherwise the best
   * suggestion is taken when it is clearly ahead of the next ("orange juic", "simple siroup"); when two are
   * equally good ("ange": Orange? Orange Juice?) nothing is picked and the suggestions come back instead.
   */
  resolve(input: string): Resolution {
    const query = fold(input);
    const exact = this.byKey.get(query);
    if (exact) return { input, term: publicTerm(exact), matchType: "exact" };

    const suggestions = this.suggest(input, 6);
    const [first, second] = suggestions;
    const rank = (s: Suggestion) => (s.matchType === "fuzzy" ? 4 : SCORE[s.matchType]);
    if (first && (!second || rank(first) < rank(second))) {
      const term = this.terms.find((t) => t.id === first.id)!;
      return { input, term: publicTerm(term), matchType: first.matchType, ...(first.matched ? { matched: first.matched } : {}) };
    }
    return { input, term: null, suggestions };
  }

  private term(id: string): Term {
    return this.terms.find((term) => term.id === id)!;
  }

  private uses(drink: Indexed, term: Term): boolean {
    for (const slug of term.memberSlugs) if (drink.slugs.has(slug)) return true;
    return false;
  }

  /** Cocktails that use the ingredient (any member of a family), A–Z. */
  cocktailsWith(termId: string): CocktailSummary[] {
    const term = this.term(termId);
    return this.drinks.filter((drink) => this.uses(drink, term)).map(summary).sort(byName);
  }

  /**
   * Cocktails that use every one of the ingredients: "vodka, mint and sugar syrup" -> drinks with all three.
   * Fewest ingredients first (the closest to what was asked), then A–Z.
   */
  cocktailsWithAll(termIds: string[]): CocktailSummary[] {
    const terms = termIds.map((id) => this.term(id));
    return this.drinks
      .filter((drink) => terms.every((term) => this.uses(drink, term)))
      .map(summary)
      .sort((a, b) => a.ingredientCount - b.ingredientCount || byName(a, b));
  }

  /**
   * "I have these": cocktails that use at least `minMatched` of the ingredients, whether or not they need
   * others too. Each result says which of the given ingredients it uses and what else it needs. Best first:
   * highest share of the recipe covered, then fewest missing, then A–Z (SPEC section 9).
   */
  pantry(termIds: string[], options: { minMatched?: number; maxMissing?: number } = {}): PantryMatch[] {
    const terms = termIds.map((id) => this.term(id));
    const have = new Set(terms.flatMap((term) => [...term.memberSlugs]));
    const minMatched = options.minMatched ?? 1;
    const results: PantryMatch[] = [];
    for (const drink of this.drinks) {
      const matched = terms.filter((term) => this.uses(drink, term)).map((term) => term.id);
      if (matched.length < Math.max(1, minMatched)) continue;
      const missing = drink.lines.filter((line) => !line.slugs.some((slug) => have.has(slug))).map((line) => line.name);
      if (options.maxMissing !== undefined && missing.length > options.maxMissing) continue;
      const total = drink.lines.length || 1;
      results.push({
        ...summary(drink),
        matched,
        missing,
        missingCount: missing.length,
        matchScore: Math.round(((total - missing.length) / total) * 100) / 100,
      });
    }
    return results.sort(
      (a, b) => b.matchScore - a.matchScore || a.missingCount - b.missingCount || byName(a, b),
    );
  }
}

function toKey(text: string) {
  const folded = fold(text);
  return { text, folded, words: folded.split(" ").filter(Boolean) };
}
