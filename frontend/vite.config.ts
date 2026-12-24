import ui from '@nuxt/ui/vite'
import vue from '@vitejs/plugin-vue'
import type { Plugin } from 'vite'
import { defineConfig } from 'vitest/config'

// Отключает две части Nuxt UI, несовместимые с CSP `'self'` (docs/adr/006-ui-library.md):
// 1. runtime/plugins/colors.js вставляет <style> на лету — цвета заданы статически в main.css;
// 2. @iconify/vue подгружает значки с api.iconify.design — значки библиотеки не используются.
function nuxtUiStrictCsp(): Plugin {
  const iconStub = '\0iconify-stub'
  let colorsReplaced = false
  return {
    name: 'nuxt-ui-strict-csp',
    enforce: 'pre',
    resolveId: (id) => (id === '@iconify/vue' ? iconStub : undefined),
    load(id) {
      if (id === iconStub) {
        return 'export const Icon = () => null\nexport const addIcon = () => false\nexport const iconLoaded = () => false'
      }
      if (id.split('?')[0]?.endsWith('/@nuxt/ui/dist/runtime/plugins/colors.js')) {
        colorsReplaced = true
        return 'export default { install() {} }'
      }
    },
    // Nuxt UI переименует файл — сборка должна упасть, а не тихо вернуть <style> на лету.
    buildEnd() {
      if (this.environment?.mode === 'build' && !colorsReplaced) {
        this.error('nuxt-ui-strict-csp: модуль цветов Nuxt UI не найден, проверьте путь')
      }
    },
  }
}

export default defineConfig({
  plugins: [
    nuxtUiStrictCsp(),
    vue(),
    ui({
      // Только светлая тема.
      colorMode: false,
      // Компоненты импортируются явно: сгенерированных d.ts в проекте нет.
      autoImport: false,
      components: false,
      icon: { clientBundle: false },
      // Стили только для используемых компонентов.
      experimental: { componentDetection: true },
      ui: { colors: { primary: 'blue', neutral: 'slate' } },
    }),
  ],
  build: { sourcemap: false },
  server: {
    port: 5173,
    // В разработке /api уходит на локальный бэкенд; в Docker то же самое делает nginx.
    proxy: { '/api': 'http://localhost:8000' },
  },
  test: {
    // Не node: в нём шаблоны собираются для сервера, то есть не так, как в браузере.
    environment: 'jsdom',
    coverage: {
      include: ['src/**/*.{ts,vue}'],
      exclude: ['src/**/*.test.ts'],
      reporter: ['text'],
      thresholds: { 100: true },
    },
  },
})
