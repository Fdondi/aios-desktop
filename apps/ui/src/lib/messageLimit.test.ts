import { describe, expect, it } from 'vitest'
import { messageLimitWords } from './words'

describe('how long a message a local AI model takes (G-04, ADR 0017)', () => {
  it('the engine runs every model with at most 16,384 tokens, so bigger models take the same', () => {
    expect(messageLimitWords(16384)).toBe(6000)
    expect(messageLimitWords(32768)).toBe(6000)
  })
  it('a model with a smaller context takes less', () => {
    expect(messageLimitWords(8192)).toBe(2000)
  })
  it('never a negative figure', () => {
    expect(messageLimitWords(1024)).toBe(0)
  })
})
