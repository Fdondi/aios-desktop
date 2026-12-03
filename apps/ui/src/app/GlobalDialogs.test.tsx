import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it } from 'vitest'
import { useExtras } from '@/lib/extras'
import { useStore } from '@/lib/store'
import type { Conversation, Message } from '@/lib/types'
import { GlobalDialogs } from './GlobalDialogs'

const initialStore = useStore.getState()
const initialExtras = useExtras.getState()

afterEach(() => {
  cleanup()
  useStore.setState(initialStore, true)
  useExtras.setState(initialExtras, true)
})

const CONVERSATION: Conversation = {
  id: 'c1',
  project_id: 'p1',
  title: 'Handbook rollout plan',
  classification_effective: 'internal',
  classification_source: 'project',
  provider_mode: 'local',
  current_provider: 'resource',
  model_id: 'claude-sonnet-5-5',
  archived: false,
  created_at: '2026-12-02T10:00:00Z',
  updated_at: '2026-12-02T10:00:00Z',
}

const message = (id: string, role: 'user' | 'assistant', content: string): Message => ({
  id,
  conversation_id: 'c1',
  role,
  content,
  classification_effective: 'internal',
  classification_source: 'project',
  status: 'complete',
  provider: 'local',
  model_id: null,
  prompt_tokens: 0,
  completion_tokens: 0,
  created_at: '2026-12-02T10:00:00Z',
})

function show() {
  render(
    <MemoryRouter>
      <GlobalDialogs />
    </MemoryRouter>,
  )
}

describe('Option 1: Allow once', () => {
  it('renders with nothing to ask (it is always on the page)', () => {
    useStore.setState({ messages: [message('m1', 'user', 'Hello')] })
    show()
    expect(screen.queryByText('This will leave your computer')).toBeNull()
  })

  it('names the model and where its provider is based, and shows the estimated cost', () => {
    useStore.setState({
      conversations: [CONVERSATION],
      messages: [message('m1', 'user', 'Draft a short email.'), message('m2', 'assistant', 'Hello everyone.')],
      allowOnce: { conversation_id: 'c1', again: false, text: 'Hello', preview: null, sendOnce: [], view: 'ask' },
    })
    useExtras.setState({
      linkedResources: [
        {
          id: 'claude',
          name: 'Claude',
          linked_at: '2026-12-02T10:00:00Z',
          monthly_limit: 25,
          spent: 0,
          uses: 0,
          models: [
            { id: 'claude-opus-5-5', name: 'Claude Opus 5.5', uses: 0, tokens_in: 0, tokens_out: 0, spent: 0, price_in: 4, price_out: 20 },
            { id: 'claude-sonnet-5-5', name: 'Claude Sonnet 5.5', uses: 0, tokens_in: 0, tokens_out: 0, spent: 0, price_in: 2, price_out: 10 },
          ],
        },
      ],
    })
    show()
    expect(screen.getByText('Send 3 messages from “Handbook rollout plan” to Claude Sonnet 5.5, run by Anthropic (based in the United States)?')).toBeTruthy()
    expect(screen.getByText('Estimated cost')).toBeTruthy()
    expect(screen.getByText('less than $0.01')).toBeTruthy()
    expect(screen.getByText('Worked out from Anthropic’s list price. Anthropic’s bill is the real figure.')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Allow once' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Stay on this computer' })).toBeTruthy()
  })
})
