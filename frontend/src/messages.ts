// Тексты ошибок строятся только по коду ответа: текст сервера не показывается.
import { ApiError } from './api'

export const APP_TITLE = 'Кабинет покупателя'

export function loginErrorMessage(e: unknown): string {
  if (e instanceof ApiError && e.status === 401) return 'Неверный логин или пароль.'
  if (e instanceof ApiError && e.status === 429) return 'Слишком много попыток, попробуйте позже.'
  return 'Не удалось войти, попробуйте ещё раз.'
}

export function demoErrorMessage(e: unknown): string {
  if (e instanceof ApiError && e.status === 404) return 'Демо-вход сейчас выключен. Войдите по логину и паролю.'
  if (e instanceof ApiError && e.status === 503) return 'Демо-данные ещё не загружены. Попробуйте позже.'
  if (e instanceof ApiError && e.status === 429) return 'Слишком много демо-входов подряд. Попробуйте позже.'
  return 'Не удалось открыть демо. Попробуйте ещё раз.'
}
