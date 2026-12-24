import ui from '@nuxt/ui/vue-plugin'
import { createApp } from 'vue'

import App from './App.vue'
import './assets/main.css'
import { setUnauthorizedHandler } from './api'
import { createAppRouter } from './router'
import { session } from './session'

const router = createAppRouter()

// 401 на любом запросе: забываем пользователя и уходим на вход; данные страницы уничтожаются.
setUnauthorizedHandler(() => {
  session.user = undefined
  void router.replace('/login')
})

createApp(App).use(router).use(ui).mount('#app')
