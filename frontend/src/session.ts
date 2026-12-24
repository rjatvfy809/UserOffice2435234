import { reactive } from 'vue'

import type { User } from './api'

// Только в памяти: в localStorage и sessionStorage ничего не пишется.
export const session = reactive<{
  // undefined — вход ещё не проверяли.
  user: User | undefined
  // Проверить вход не удалось (не 401).
  failed: boolean
  // Сообщение для формы входа, например о неудачном демо-входе.
  notice: string
}>({ user: undefined, failed: false, notice: '' })
