import { expect, test } from 'vitest'

import { badgeKind, countPositions, formatMoney, positionsOf } from './format'
import { parseDemo, parseState } from './query'

const nb = (s: string) => s.replaceAll(' ', '\u00a0')

test.each([
  [13178600, '131 786 ₽'],
  [0, '0 ₽'],
  [5, '0,05 ₽'],
  [100050, '1 000,50 ₽'],
  [-12345, '−123,45 ₽'],
  [900719925474099, '9 007 199 254 740,99 ₽'],
])('деньги: %i копеек', (kopecks, expected) => {
  expect(formatMoney(kopecks)).toBe(nb(expected))
})

test('нецелые копейки не округляются молча', () => {
  expect(formatMoney(10.5)).toBe('сумма уточняется')
})

test('склонения', () => {
  expect([1, 2, 5, 11, 21, 104].map(countPositions)).toEqual([
    '1 позиция',
    '2 позиции',
    '5 позиций',
    '11 позиций',
    '21 позиция',
    '104 позиции',
  ])
  expect(positionsOf(9, 10)).toBe('9 из 10 позиций')
  expect(positionsOf(0, 1)).toBe('0 из 1 позиции')
  expect(positionsOf(3, 21)).toBe('3 из 21 позиции')
  expect(positionsOf(2, 11)).toBe('2 из 11 позиций')
})

test('state и demo принимаются только из белого списка', () => {
  expect(parseState('shipped')).toBe('shipped')
  for (const bad of ['cancelled', '', 'SHIPPED', ['shipped'], undefined, null, 'constructor']) {
    expect(parseState(bad)).toBeNull()
  }
  expect(parseDemo('1')).toBe(true)
  for (const bad of ['0', 'true', ['1'], null]) expect(parseDemo(bad)).toBe(false)
})

test('вид плашки: неизвестный код даёт нейтральный', () => {
  expect(badgeKind('payment', 'paid').color).toBe('success')
  expect(badgeKind('item', 'pending').color).toBe('neutral')
  expect(badgeKind('processing', 'new_code').color).toBe('neutral')
  expect(badgeKind('processing', 'toString').color).toBe('neutral')
})
