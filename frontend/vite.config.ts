import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

declare const process: { env: Record<string, string | undefined> } // avoids pulling in @types/node

// dev: the browser calls /api on the Vite server, which forwards to the backend
const apiTarget = process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': {
        target: apiTarget,
        // backend not running: answer 502 with a clear Arabic reason (Vite's default is a bare 500)
        configure: (proxy) => {
          proxy.on('error', (_err, _req, res) => {
            const r = res as unknown as { headersSent?: boolean; writeHead?: Function; end: Function }
            if (typeof r.writeHead !== 'function' || r.headersSent) return
            r.writeHead(502, { 'Content-Type': 'application/json; charset=utf-8' })
            r.end(JSON.stringify({ detail: `الخادم الخلفي متوقف (${apiTarget}). شغّليه من start.ps1 ثم حدّثي الصفحة.` }))
          })
        },
      },
    },
  },
})
