import { describe, expect, it } from 'vitest'
import { AnswerKnowledge } from '@aios/bridge-contract'
import { coverageLine, suggestionsOf } from './KnowledgeAnswer'

describe('answers from My secure knowledge', () => {
  it('say how much of the library was searched (whole-library F8)', () => {
    expect(coverageLine({ kind: 'answer', searched: 412, total: 430, waiting: 18, failed: 0 })).toBe(
      'Searched 412 of 430 documents. 18 are still being read.',
    )
    expect(coverageLine({ kind: 'find', searched: 3, total: 4, waiting: 0, failed: 1 })).toBe(
      'Searched 3 of 4 documents. 1 could not be read.',
    )
    expect(coverageLine({ kind: 'answer', searched: 1, total: 1, waiting: 1 })).toBe('Searched 1 of 1 document. 1 is still being read.')
  })

  it('say nothing about coverage for documents the person chose', () => {
    expect(coverageLine({ kind: 'chosen' })).toBeNull()
  })

  it('offer the documents that seem to hold the answer to a normal question (found in QA)', () => {
    const k = AnswerKnowledge.parse({ kind: 'none', used: false, suggest: [{ doc_id: 'd1', name: 'Employee handbook.docx' }] })
    expect(suggestionsOf(k)).toEqual([{ doc_id: 'd1', name: 'Employee handbook.docx' }])
    expect(coverageLine(k)).toBeNull() // nothing was searched for the answer itself
    expect(suggestionsOf({ kind: 'answer', used: true, suggest: [{ doc_id: 'd1', name: 'x' }] })).toEqual([])
    expect(suggestionsOf({ kind: 'none' })).toEqual([])
  })
})

describe('Use my knowledge (found in testing)', () => {
  it('clears the chosen files when Auto or Off is chosen, and unticking keeps the setting', async () => {
    const { useKnowledgeUse } = await import('./knowledgeUse')
    const s = useKnowledgeUse.getState()
    s.toggle('c9', 'd1')
    expect(useKnowledgeUse.getState().mode.c9).toBe('chosen')
    useKnowledgeUse.getState().setMode('c9', 'auto')
    expect(useKnowledgeUse.getState().chosen.c9).toEqual([])
    useKnowledgeUse.getState().setChosen('c9', ['d1'])
    useKnowledgeUse.getState().setMode('c9', 'chosen')
    useKnowledgeUse.getState().toggle('c9', 'd1') // untick the last file
    expect(useKnowledgeUse.getState().mode.c9).toBe('chosen')
    useKnowledgeUse.getState().setMode('c9', 'off')
    expect(useKnowledgeUse.getState().chosen.c9).toEqual([])
  })
})
