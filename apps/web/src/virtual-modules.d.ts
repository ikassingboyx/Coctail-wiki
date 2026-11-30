declare module 'virtual:drink-colors' {
  /** Cocktail slug -> liquid colour (#RRGGBB) read from its SVG at build time (see vite.config.ts). */
  const drinkColors: Record<string, string>
  export default drinkColors
}
