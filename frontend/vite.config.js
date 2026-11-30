import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const proxy = {
  '^/api(?:/|$)': {
    target: process.env.ALTAS_API_PROXY_TARGET || 'http://127.0.0.1:8000',
    changeOrigin: true,
    rewrite: (path) => path.replace(/^\/api/, ''),
  },
}

export default defineConfig({
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
})
