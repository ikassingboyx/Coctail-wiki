import "dotenv/config";

import { timingSafeEqual } from "node:crypto";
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
