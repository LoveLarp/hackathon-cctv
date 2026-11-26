import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// The API runs on localhost:8000. In dev every /api and /ws call is proxied there,
// so moving from the mock to the real backend only means dropping VITE_MOCK.
const target = process.env.API_TARGET || 'http://localhost:8000'

export default defineConfig({
  plugins: [vue()],
  base: './',
  build: { target: 'es2022', chunkSizeWarningLimit: 900 },
  server: {
    port: 5173,
    proxy: {
      '/api': { target, changeOrigin: true },
      '/ws': { target: target.replace(/^http/, 'ws'), ws: true },
    },
  },
  preview: { port: 4173 },
})
