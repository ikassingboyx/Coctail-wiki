import "dotenv/config";

import { createHash, timingSafeEqual } from "node:crypto";
import { fileURLToPath } from "node:url";

import compress from "@fastify/compress";
import cors from "@fastify/cors";
import sensible from "@fastify/sensible";
import fastifyStatic from "@fastify/static";
import Fastify, { type FastifyReply, type FastifyRequest } from "fastify";
import { z } from "zod";

import { cocktailStore } from "./cocktailStore.js";
import { newCocktailSchema, RecipeExistsError, saveCocktail } from "./recipes.js";

const app = Fastify({ logger: true });

await app.register(cors, {
  origin: true,
});

await app.register(sensible);

// gzip/brotli for JSON and SVG responses (the cocktail list drops from ~97 KB to ~17 KB).
await app.register(compress, { threshold: 1024 });

/**
 * Drink and ingredient pictures: /svg/cocktails/<slug>/<slug>.svg and /svg/ingredients/<slug>/<slug>.svg.
 * File names never change, but the drawings can be redrawn, so cache for a day and revalidate by ETag.
 */
const svgRoot = fileURLToPath(new URL("../../../assets/svg/", import.meta.url));
await app.register(fastifyStatic, {
  root: svgRoot,
  prefix: "/svg/",
  decorateReply: false,
  maxAge: "1d",
  allowedPath: (pathName) => pathName.startsWith("/cocktails/") || pathName.startsWith("/ingredients/"),
});

/** Step-by-step making-of animations: /animations/<slug>/<slug>.svg (assets/animations/). */
const animationsRoot = fileURLToPath(new URL("../../../assets/animations/", import.meta.url));
await app.register(fastifyStatic, {
  root: animationsRoot,
  prefix: "/animations/",
  decorateReply: false,
  maxAge: "1d",
  allowedPath: (pathName) => pathName.endsWith(".svg"),
});

await cocktailStore.reload();

/** Short browser cache; after that the browser revalidates and gets a 304 if nothing changed. */
const API_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=86400";

function sendCached<T>(request: FastifyRequest, reply: FastifyReply, etag: string, body: T) {
  reply.header("cache-control", API_CACHE_CONTROL).header("etag", etag);
  const ifNoneMatch = request.headers["if-none-match"];
  if (ifNoneMatch && ifNoneMatch.split(",").some((tag) => tag.trim() === etag)) {
    return reply.status(304).send();
  }
  return body;
}

app.get("/api/v1/health", async () => {
  return {
    status: "ok",
    service: "cocktail-wiki-api",
    timestamp: new Date().toISOString(),
  };
});

app.get("/api/v1/cocktails", async (request, reply) => {
  const { body, etag } = cocktailStore.list();
  return sendCached(request, reply, etag, body);
});

app.get("/api/v1/cocktails/:slug", async (request, reply) => {
  const { slug } = request.params as { slug: string };
  const entry = cocktailStore.get(slug);

  if (!entry) {
    return reply.notFound("Cocktail not found");
  }

  return sendCached(request, reply, entry.etag, entry.cocktail);
});

/** A response whose ETag is the hash of its body (search results change only when the recipes do). */
function sendHashed<T>(request: FastifyRequest, reply: FastifyReply, body: T) {
  const etag = `"${createHash("sha1").update(JSON.stringify(body)).digest("base64url")}"`;
  return sendCached(request, reply, etag, body);
}

/**
 * Ingredient list from the query string: `?ingredients=vodka,mint,simple syrup` (commas) or repeated
 * `?ingredients=vodka&ingredients=mint`. Each entry may be an id ("orange-juice") or what a person would type
 * ("Fresh orange juice", "simple siroup"): the index resolves it (IngredientIndex.resolve).
 */
const ingredientListSchema = z
  .union([z.string(), z.array(z.string())])
  .default("")
  .transform((value) =>
    [value]
      .flat()
      .flatMap((entry) => entry.split(","))
      .map((entry) => entry.trim())
      .filter(Boolean),
  )
  .pipe(
    z
      .array(z.string().max(80, "an ingredient is at most 80 characters"))
      .min(1, "give at least one ingredient")
      .max(25, "at most 25 ingredients"),
  );

function badQuery(reply: FastifyReply, error: z.ZodError) {
  return reply.status(400).send({
    statusCode: 400,
    error: "Bad Request",
    message: "Invalid query",
    issues: z.flattenError(error),
  });
}

/** Resolves each entry; the same ingredient given twice ("lime", "lime juice") counts once. */
function resolveIngredients(entries: string[]) {
  const resolutions = entries.map((entry) => cocktailStore.ingredients.resolve(entry));
  const resolved = resolutions.filter((r) => r.term !== null);
  const unknown = resolutions.filter((r) => r.term === null);
  const ids = [...new Set(resolved.map((r) => r.term.id))];
  return { resolved, unknown, ids };
}

/** Every ingredient and ingredient family that at least one cocktail uses, A–Z, with how many drinks use it. */
app.get("/api/v1/ingredients", async (request, reply) => {
  const ingredients = cocktailStore.ingredients.list();
  return sendHashed(request, reply, { count: ingredients.length, ingredients });
});

/**
 * Search hints while typing an ingredient: `?q=simple siroup&limit=8`. Folds case, accents and punctuation,
 * knows alias wordings and families ("rum" -> every rum) and forgives small typos.
 */
app.get("/api/v1/ingredients/suggest", async (request, reply) => {
  const parsed = z
    .object({
      q: z.string().max(80).default(""),
      limit: z.coerce.number().int().min(1).max(50).default(8),
    })
    .safeParse(request.query);
  if (!parsed.success) return badQuery(reply, parsed.error);
  const { q, limit } = parsed.data;
  return sendHashed(request, reply, { query: q, suggestions: cocktailStore.ingredients.suggest(q, limit) });
});

/**
 * Every cocktail that uses one ingredient: `/api/v1/ingredients/orange-juice/cocktails`. The ingredient may be
 * an id, a family ("rum") or any wording the hints would resolve ("Fresh Orange Juice", "orange juic").
 * An unknown one is a 404 that carries the closest suggestions.
 */
app.get("/api/v1/ingredients/:ingredient/cocktails", async (request, reply) => {
  const { ingredient } = request.params as { ingredient: string };
  const resolution = cocktailStore.ingredients.resolve(ingredient);
  if (resolution.term === null) {
    return reply.status(404).send({
      statusCode: 404,
      error: "Not Found",
      message: `No ingredient called "${ingredient}"`,
      suggestions: resolution.suggestions,
    });
  }
  const cocktails = cocktailStore.ingredients.cocktailsWith(resolution.term.id);
  return sendHashed(request, reply, { ingredient: resolution, total: cocktails.length, cocktails });
});

/**
 * Cocktails that use every given ingredient (what the site's ingredient search shows):
 * `/api/v1/search/by-ingredients?ingredients=vodka,mint,simple syrup`. Fewest ingredients first.
 * `ingredients` says how each entry was read; `unknown` lists entries that matched nothing, with suggestions
 * (no cocktail can contain an unknown ingredient, so then the list is empty). With two or more ingredients,
 * `withoutEach` says how many cocktails there would be without each one, so a search that finds nothing can
 * offer "without mint: 2 cocktails".
 */
app.get("/api/v1/search/by-ingredients", async (request, reply) => {
  const parsed = ingredientListSchema.safeParse((request.query as Record<string, unknown>).ingredients);
  if (!parsed.success) return badQuery(reply, parsed.error);
  const { resolved, unknown, ids } = resolveIngredients(parsed.data);
  const index = cocktailStore.ingredients;
  const cocktails = unknown.length ? [] : index.cocktailsWithAll(ids);
  const withoutEach =
    ids.length > 1 && !unknown.length
      ? ids.map((id) => ({ id, total: index.cocktailsWithAll(ids.filter((other) => other !== id)).length }))
      : [];
  return sendHashed(request, reply, { ingredients: resolved, unknown, total: cocktails.length, withoutEach, cocktails });
});

/**
 * "This is what I have": cocktails that use some of the given ingredients, not necessarily all of them, each
 * with the given ingredients it uses (`matched`) and the recipe lines still missing (`missing`). Best first:
 * share of the recipe covered, then fewest missing. The site's "What I have" search calls it with maxMissing=3.
 *   ?ingredients=vodka,rum,mint,basil,gin,bitters,orange juice   what you have
 *   &minMatched=2      only drinks using at least 2 of them (default 1)
 *   &maxMissing=0      only drinks missing at most this many lines (0 = can make it now)
 *   &limit=50          at most this many results (default all)
 * Unknown entries are skipped and listed in `unknown` with suggestions.
 */
app.get("/api/v1/search/pantry", async (request, reply) => {
  const query = request.query as Record<string, unknown>;
  const ingredients = ingredientListSchema.safeParse(query.ingredients);
  if (!ingredients.success) return badQuery(reply, ingredients.error);
  const options = z
    .object({
      minMatched: z.coerce.number().int().min(1).max(25).default(1),
      maxMissing: z.coerce.number().int().min(0).max(50).optional(),
      limit: z.coerce.number().int().min(1).max(1000).optional(),
    })
    .safeParse(query);
  if (!options.success) return badQuery(reply, options.error);

  const { resolved, unknown, ids } = resolveIngredients(ingredients.data);
  const { minMatched, maxMissing, limit } = options.data;
  const matches = ids.length ? cocktailStore.ingredients.pantry(ids, { minMatched, maxMissing }) : [];
  return sendHashed(request, reply, {
    ingredients: resolved,
    unknown,
    total: matches.length,
    canMakeNow: matches.filter((match) => match.missingCount === 0).length,
    cocktails: limit ? matches.slice(0, limit) : matches,
  });
});

/**
 * Admin auth: when ADMIN_API_KEY is set, requests must send it in the `x-api-key` header.
 * When it is not set, admin endpoints only work outside production (local development).
 */
const adminApiKey = process.env.ADMIN_API_KEY;
const isProduction = process.env.NODE_ENV === "production";

if (!adminApiKey) {
  app.log.warn(
    isProduction
      ? "ADMIN_API_KEY is not set: admin endpoints are disabled"
      : "ADMIN_API_KEY is not set: admin endpoints are open (development only)",
  );
}

function isAuthorizedAdmin(request: FastifyRequest): boolean {
  if (!adminApiKey) {
    return !isProduction;
  }
  const sent = request.headers["x-api-key"];
  if (typeof sent !== "string") {
    return false;
  }
  const a = Buffer.from(sent);
  const b = Buffer.from(adminApiKey);
  return a.length === b.length && timingSafeEqual(a, b);
}

/**
 * Create a cocktail recipe: validates the JSON body and saves it as data/recipes/cocktails/<slug>.json.
 * `slug` and `id` are optional (derived from the name); `garnish` defaults to null and `tags` to [].
 * After saving, the cocktail pipeline (scripts/pipeline/check_new.py) picks up any new ingredients and SVGs.
 */
app.post("/api/v1/admin/cocktails", async (request, reply) => {
  if (!isAuthorizedAdmin(request)) {
    throw reply.unauthorized("Missing or invalid x-api-key");
  }

  const parsed = newCocktailSchema.safeParse(request.body);
  if (!parsed.success) {
    return reply.status(400).send({
      statusCode: 400,
      error: "Bad Request",
      message: "Invalid recipe",
      issues: z.flattenError(parsed.error),
    });
  }

  if (parsed.data.id && cocktailStore.hasId(parsed.data.id)) {
    throw reply.conflict(`A cocktail with id "${parsed.data.id}" already exists`);
  }

  try {
    const cocktail = await saveCocktail(parsed.data);
    request.log.info({ slug: cocktail.slug }, "cocktail recipe saved");
    await cocktailStore.reload();
    return reply
      .status(201)
      .header("location", `/api/v1/cocktails/${cocktail.slug}`)
      .send(cocktail);
  } catch (error) {
    if (error instanceof RecipeExistsError) {
      throw reply.conflict(`A cocktail with slug "${error.message}" already exists`);
    }
    if (error instanceof z.ZodError) {
      return reply.status(400).send({
        statusCode: 400,
        error: "Bad Request",
        message: "Invalid recipe",
        issues: z.flattenError(error),
      });
    }
    throw error;
  }
});

const port = Number(process.env.PORT ?? 3000);
const host = process.env.HOST ?? "0.0.0.0";

try {
  await app.listen({ port, host });
} catch (error) {
  app.log.error(error);
  process.exit(1);
}
