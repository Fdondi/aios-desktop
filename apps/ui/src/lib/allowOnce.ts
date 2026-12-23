/**
 * "Allow once" (Resources page): before anything goes to a linked cloud AI model, the person sees
 * what would be sent and where, and allows it, every time. The question lives in the store and is
 * shown by GlobalDialogs; the answer comes back here.
 *
 * Prompt masking: the question also says which private details will be hidden (a preview from
 * the backend), and Review lets the person change that. Details they choose to send this time
 * only come back with the answer (``sendOnce``). If the check cannot be made, nothing is asked
 * and nothing is sent ("failed").
 */
import type { DocumentEstimate, DocumentKind, MaskPreview } from '@aios/bridge-contract'
import { errorCode } from '@aios/bridge-contract'
import { bridge } from '@/bridge'
import { useStore } from './store'

export interface AllowOnceAnswer {
  allowed: boolean
  sendOnce: string[]
}

export interface AllowOnceQuestion {
  conversation_id: string
  again: boolean
  /** The new message (a send), or null (Ask again: the last question). */
  text: string | null
  /** What will be hidden; null when the backend has no masking preview to give. */
  preview: MaskPreview | null
  sendOnce: string[]
  view: 'ask' | 'review'
  /** Documents as output (R4): a document is several requests, asked for together. */
  document?: DocumentAsk | null
}

export interface DocumentAsk {
  kind: DocumentKind
  estimate: DocumentEstimate | null
  /** The plan's sections; null before there is a plan (the range is shown). */
  sections: number | null
}

let pending: ((answer: AllowOnceAnswer) => void) | null = null

/** The preview for a send or Ask again; "failed" when the check could not be made. */
export async function maskPreview(conversationId: string, again: boolean, text: string | null, sendOnce: string[] = []): Promise<MaskPreview | null | 'failed'> {
  try {
    return await bridge().conversations.maskingPreview(conversationId, {
      scope: again ? 'regenerate' : 'send',
      ...(text !== null ? { text } : {}),
      ...(sendOnce.length ? { send_once: sendOnce } : {}),
    })
  } catch (err) {
    return errorCode(err) === 'masking_failed' ? 'failed' : null
  }
}

/** Ask the person; resolves with "Allow once" or "Stay on this computer", or "failed". */
export async function askAllowOnce(conversationId: string, again = false, text: string | null = null, review = false, document: DocumentAsk | null = null): Promise<AllowOnceAnswer | 'failed'> {
  pending?.({ allowed: false, sendOnce: [] }) // an older question that was never answered counts as no
  pending = null
  const preview = await maskPreview(conversationId, again, text)
  if (preview === 'failed') return 'failed'
  const shown = preview?.applies ? preview : null
  useStore.setState({ allowOnce: { conversation_id: conversationId, again, text, preview: shown, sendOnce: [], view: review && shown ? 'review' : 'ask', document } })
  return new Promise((resolve) => {
    pending = resolve
  })
}

export function answerAllowOnce(allowed: boolean): void {
  const question = useStore.getState().allowOnce
  useStore.setState({ allowOnce: null })
  const resolve = pending
  pending = null
  resolve?.({ allowed, sendOnce: allowed ? (question?.sendOnce ?? []) : [] })
}

/** Change the question while it is open (Review: a choice, a view). */
export function updateAllowOnce(patch: Partial<AllowOnceQuestion>): void {
  const question = useStore.getState().allowOnce
  if (question) useStore.setState({ allowOnce: { ...question, ...patch } })
}
