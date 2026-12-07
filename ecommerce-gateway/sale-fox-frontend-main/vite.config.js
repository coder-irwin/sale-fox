import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { existsSync, readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'

// Dev server only (production = Flask serving dist/). Bound to this machine; the /api proxy adds the API
// token from SALEFOX_API_TOKEN or ~/.sale-fox/api_token (see backend security.py).
const tokenFile = process.env.SALEFOX_TOKEN_FILE || join(homedir(), '.sale-fox', 'api_token')
const apiToken = process.env.SALEFOX_API_TOKEN || (existsSync(tokenFile) ? readFileSync(tokenFile, 'utf8').trim() : '')
const apiPort = process.env.SALEFOX_API_PORT || '5077'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: {
      '/api': {
        target: `http://127.0.0.1:${apiPort}`,
        changeOrigin: true,
        headers: apiToken ? { 'X-SaleFox-Token': apiToken } : {},
      },
    },
  },
})
