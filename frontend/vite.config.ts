import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    // В разработке /api уходит на локальный бэкенд; в Docker то же самое делает nginx.
    proxy: { '/api': 'http://localhost:8000' },
  },
  test: { environment: 'node' },
})
