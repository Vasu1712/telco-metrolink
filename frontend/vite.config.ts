import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// FastAPI serves the built app (frontend/dist) and the API from one origin.
// `npm run dev` proxies /api to the backend so the dev server stays same-origin too.
const apiTarget = process.env.METROLINK_API ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': apiTarget },
  },
})
