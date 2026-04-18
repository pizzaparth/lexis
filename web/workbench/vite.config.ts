import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

/** Every current browser reads woff2, so leave KaTeX's older font formats out of the bundle. */
const woff2Only: Plugin = {
  name: 'woff2-only',
  enforce: 'pre',
  transform(code, id) {
    if (!id.includes('katex') || !id.endsWith('.css')) return
    return code.replace(/,url\([^)]*\.(?:woff|ttf)\) format\("[a-z]+"\)/g, '')
  },
}

export default defineConfig({
  plugins: [woff2Only, react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8420' } },
  build: { outDir: '../../src/lexis/server/static', emptyOutDir: true, chunkSizeWarningLimit: 700 },
})
