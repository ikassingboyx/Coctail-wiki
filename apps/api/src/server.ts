import "dotenv/config";

import { readdir, readFile } from "node:fs/promises";

import cors from "@fastify/cors";
import sensible from "@fastify/sensible";
import Fastify from "fastify";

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
  const cocktailsDir = new URL("../../../data/recipes/cocktails/", import.meta.url);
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

const port = Number(process.env.PORT ?? 3000);
const host = process.env.HOST ?? "0.0.0.0";

try {
  await app.listen({ port, host });
} catch (error) {
  app.log.error(error);
  process.exit(1);
}
