import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import { svelte } from '@sveltejs/vite-plugin-svelte'
import tailwindcss from '@tailwindcss/vite'

// L'interface compilée est servie par FastAPI depuis app/static
export default defineConfig({
  plugins: [svelte(), tailwindcss()],
  resolve: { alias: { $lib: fileURLToPath(new URL('./src/lib', import.meta.url)) } },
  // Deux pages : l'appli, et la carte des invités (0.20.0), qui ne contient rien de l'appli
  build: {
    outDir: '../app/static',
    emptyOutDir: true,
    rollupOptions: { input: { index: fileURLToPath(new URL('./index.html', import.meta.url)), invites: fileURLToPath(new URL('./invites.html', import.meta.url)) } },
  },
  server: { proxy: { '/api': 'http://127.0.0.1:8092', '/health': 'http://127.0.0.1:8092', '/invites': 'http://127.0.0.1:8092' } },
})
