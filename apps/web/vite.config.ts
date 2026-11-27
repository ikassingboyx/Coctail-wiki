import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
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
