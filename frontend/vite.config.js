import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const backend = 'http://127.0.0.1:8000'
const proxy = {
  changeOrigin: true,
  target: backend,
}

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    // Browser requests stay on http://localhost:5173. Vite forwards them to
    // FastAPI, avoiding cross-origin fetches during local development.
    proxy: {
      '/api': { ...proxy },
      '/docs': { ...proxy },
      '/redoc': { ...proxy },
      '/openapi.json': { ...proxy },
    },
  },
})
