import { describe, expect, it } from 'vitest'
import { isFigure, plainText } from './figures'

describe('figures in a document table', () => {
  it('a cell that is only a figure lines up on the right', () => {
    for (const text of ['€184,200', '96%', '-3.5', '1 250,50 €', '2026']) expect(isFigure(text)).toBe(true)
  })
  it('words with a number in them stay on the left', () => {
    for (const text of ['60 days', '+4% from 1 October', 'None', '', 'Q4']) expect(isFigure(text)).toBe(false)
  })
  it('reads the words under the marks', () => {
    expect(plainText([<strong key="a">96</strong>, '%'])).toBe('96%')
  })
})
