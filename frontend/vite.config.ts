import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const localServer = { host: '127.0.0.1', port: 5173, strictPort: true }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: localServer,
  preview: localServer,
  test: {
    environment: 'jsdom',
  },
})
