import { expect, test } from 'vitest'

import { ApiError } from './api'
import { demoErrorMessage, loginErrorMessage } from './messages'

test.each([
  [401, 'Неверный логин или пароль.'],
  [429, 'Слишком много попыток, попробуйте позже.'],
  [500, 'Не удалось войти, попробуйте ещё раз.'],
])('вход: код %i', (status, message) => {
  expect(loginErrorMessage(new ApiError(status, 'текст сервера'))).toBe(message)
})

test.each([
  [404, 'Демо-вход сейчас выключен. Войдите по логину и паролю.'],
  [503, 'Демо-данные ещё не загружены. Попробуйте позже.'],
  [429, 'Слишком много демо-входов подряд. Попробуйте позже.'],
  [500, 'Не удалось открыть демо. Попробуйте ещё раз.'],
])('демо-вход: код %i', (status, message) => {
  expect(demoErrorMessage(new ApiError(status, 'текст сервера'))).toBe(message)
})

test('обрыв сети не показывает техническую ошибку', () => {
  const error = new TypeError('Failed to fetch')

  expect(loginErrorMessage(error)).toBe('Не удалось войти, попробуйте ещё раз.')
  expect(demoErrorMessage(error)).toBe('Не удалось открыть демо. Попробуйте ещё раз.')
})
