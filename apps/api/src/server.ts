import "dotenv/config";

import { timingSafeEqual } from "node:crypto";
import { readdir, readFile } from "node:fs/promises";

import cors from "@fastify/cors";
import sensible from "@fastify/sensible";
import Fastify, { type FastifyRequest } from "fastify";
import { z } from "zod";

import { cocktailsDir, newCocktailSchema, RecipeExistsError, saveCocktail } from "./recipes.js";

type CocktailIngredient = {
  name: string;
  amount: string;
};

type Cocktail = {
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

const app = Fastify({ logger: true });

await app.register(cors, {
  origin: true,
});

await app.register(sensible);

async function loadCocktails(): Promise<Cocktail[]> {
  const entries = await readdir(cocktailsDir, { withFileTypes: true });

  const files = entries
    .filter((entry) => entry.isFile() && entry.name.endsWith(".json"))
    .sort((left, right) => left.name.localeCompare(right.name));

  const cocktails = await Promise.all(
    files.map(async (entry) => {
      const fileUrl = new URL(entry.name, cocktailsDir);
      const fileContents = await readFile(fileUrl, "utf8");
      const cocktail = JSON.parse(fileContents) as Partial<Cocktail> & {
        name?: string;
        slug?: string;
      };

      return {
        id: cocktail.id ?? cocktail.slug ?? entry.name.replace(/\.json$/, ""),
        name: cocktail.name ?? "Unnamed cocktail",
        slug: cocktail.slug ?? entry.name.replace(/\.json$/, ""),
        difficulty: cocktail.difficulty,
        preparationMethod: cocktail.preparationMethod,
        glassware: cocktail.glassware,
        garnish: cocktail.garnish,
        ingredients: cocktail.ingredients ?? [],
        steps: cocktail.steps ?? [],
        tags: cocktail.tags ?? [],
      } satisfies Cocktail;
    }),
  );

  return cocktails;
}

app.get("/api/v1/health", async () => {
  return {
    status: "ok",
    service: "cocktail-wiki-api",
    timestamp: new Date().toISOString(),
  };
});

app.get("/api/v1/cocktails", async () => {
  const cocktails = await loadCocktails();

  return {
    count: cocktails.length,
    cocktails,
  };
});

app.get("/api/v1/cocktails/:slug", async (request, reply) => {
  const { slug } = request.params as { slug: string };
  const cocktails = await loadCocktails();
  const cocktail = cocktails.find(
    (item) => item.slug === slug || item.id === slug,
  );

  if (!cocktail) {
    throw reply.notFound("Cocktail not found");
  }

  return cocktail;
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

  const existing = await loadCocktails();
  if (parsed.data.id && existing.some((cocktail) => cocktail.id === parsed.data.id)) {
    throw reply.conflict(`A cocktail with id "${parsed.data.id}" already exists`);
  }

  try {
    const cocktail = await saveCocktail(parsed.data);
    request.log.info({ slug: cocktail.slug }, "cocktail recipe saved");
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
