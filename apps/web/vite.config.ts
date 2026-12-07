import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

/** assets/svg/cocktails/<slug>/<slug>.svg (the API serves the same files under /svg/cocktails/). */
const cocktailSvgDir = fileURLToPath(new URL('../../assets/svg/cocktails/', import.meta.url))

/**
 * `import drinkColors from 'virtual:drink-colors'` -> { [slug]: '#RRGGBB' }, the fill of `#liquid`
 * in every cocktail SVG (assets/SVGSPEC.md). The home page lights each drink's card in its colour.
 * Only the colours are bundled (~4 KB), not the SVGs. In dev the map is rebuilt when a cocktail SVG
 * is added or redrawn, so drinks from the add-cocktail pipeline light up without a restart.
 */
function drinkColors(): Plugin {
  const publicId = 'virtual:drink-colors'
  const resolvedId = `\0${publicId}`

  function readColors(): Record<string, string> {
    const colors: Record<string, string> = {}
    let slugs: string[] = []
    try {
      slugs = readdirSync(cocktailSvgDir)
    } catch {
      return colors
    }
    for (const slug of slugs) {
      let svg: string
      try {
        svg = readFileSync(join(cocktailSvgDir, slug, `${slug}.svg`), 'utf8')
      } catch {
        continue
      }
      const liquid = svg.match(/<[a-z]+\b[^>]*\bid="liquid"[^>]*>/i)?.[0]
      const fill = liquid?.match(/\bfill="(#[0-9a-f]{6})"/i)?.[1]
      if (fill) colors[slug] = fill.toUpperCase()
    }
    return colors
  }

  return {
    name: 'drink-colors',
    resolveId: (id) => (id === publicId ? resolvedId : undefined),
    load: (id) => (id === resolvedId ? `export default ${JSON.stringify(readColors())}` : undefined),
    configureServer(server) {
      server.watcher.add(cocktailSvgDir)
      const refresh = (file: string) => {
        if (!file.startsWith(cocktailSvgDir) || !file.endsWith('.svg')) return
        const client = server.environments.client
        const module = client.moduleGraph.getModuleById(resolvedId)
        if (module) void client.reloadModule(module)
      }
      server.watcher.on('add', refresh).on('change', refresh).on('unlink', refresh)
    },
  }
}

export default defineConfig({
  plugins: [react(), drinkColors()],
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:3000',
        changeOrigin: true,
      },
      // Drink and ingredient SVGs are served by the API (assets/svg/).
      '/svg': {
        target: 'http://localhost:3000',
        changeOrigin: true,
      },
      // Making-of animations (assets/animations/).
      '/animations': {
        target: 'http://localhost:3000',
        changeOrigin: true,
      },
    },
  },
})
