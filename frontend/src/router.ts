import {
  createRouter,
  createWebHistory,
  START_LOCATION,
  type RouterHistory,
} from 'vue-router'

import { api, ApiError } from './api'
import { demoErrorMessage } from './messages'
import HomePage from './pages/HomePage.vue'
import LoginPage from './pages/LoginPage.vue'
import NotFoundPage from './pages/NotFoundPage.vue'
import OrderPage from './pages/OrderPage.vue'
import { parseDemo } from './query'
import { session } from './session'

export const APP_TITLE = 'Кабинет покупателя'

type Place = { name?: unknown; path: string }

/**
 * Сменилась ли страница так, что фокус пора перенести на содержимое. Первая загрузка (вместе с
 * переходом с `/` на заявку) и смена только query не считаются: иначе кнопки теряют фокус.
 */
export function isPageChange(to: Place, from: Place): boolean {
  if (from === START_LOCATION || to.path === from.path) return false
  return !(from.name === 'home' && to.name === 'order')
}

export function createAppRouter(history: RouterHistory = createWebHistory()) {
  const router = createRouter({
    history,
    routes: [
      { path: '/', name: 'home', component: HomePage },
      { path: '/login', name: 'login', component: LoginPage, meta: { title: 'Вход' } },
      { path: '/orders/:number', name: 'order', component: OrderPage },
      { path: '/:rest(.*)*', name: 'not-found', component: NotFoundPage, meta: { title: 'Страница не найдена' } },
    ],
  })

  router.beforeEach(async (to) => {
    if ('demo' in to.query) {
      const { demo, ...query } = to.query
      // Параметр убирается из адреса в любом случае.
      if (!parseDemo(demo)) return { path: to.path, query, replace: true }
      try {
        session.user = await api.demoLogin()
        session.failed = false
        session.notice = ''
        return { path: to.path === '/login' ? '/' : to.path, query, replace: true }
      } catch (e) {
        session.notice = demoErrorMessage(e)
        return { path: '/login', replace: true }
      }
    }
    if (!session.user) {
      try {
        session.user = await api.me()
        session.failed = false
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 401)) {
          session.failed = true
          return true
        }
        session.failed = false
      }
    }
    if (!session.user && to.name !== 'login') return { path: '/login', replace: true }
    if (session.user && to.name === 'login') {
      // Форма входа не покажется: сообщение для неё не должно всплыть позже, после выхода.
      session.notice = ''
      return { path: '/', replace: true }
    }
    return true
  })

  router.afterEach((to) => {
    const title = to.meta.title
    document.title = typeof title === 'string' ? `${title} — ${APP_TITLE}` : APP_TITLE
  })

  return router
}
