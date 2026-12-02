import type { MaskDetail } from '@aios/bridge-contract'
import { api } from '@/lib/api'
import { useStore } from '@/lib/store'
import type { MaskPick } from './MaskReview'

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase()

/**
 * Apply one choice from Review. "Send this time" lives only in this send (``sendOnce``);
 * "Always send in this conversation" is kept with the conversation on this computer; "Keep
 * hidden" undoes either. Returns the new ``sendOnce``.
 */
export async function applyPick(conversationId: string, detail: MaskDetail, pick: MaskPick, sendOnce: string[]): Promise<string[]> {
  let next = sendOnce.filter((v) => !same(v, detail.value))
  if (pick === 'once') next = [...next, detail.value]
  if (pick === 'always') await api.masking.choose(conversationId, detail.value, 'send')
  else if (detail.always_send) await api.masking.choose(conversationId, detail.value, null)
  return next
}

/** "Hide this" for the rest of the conversation; "Always hide it" also adds it to the person's list. */
export async function applyHide(conversationId: string, text: string, always: boolean): Promise<void> {
  await api.masking.choose(conversationId, text, 'hide')
  const workspaceId = useStore.getState().ui.workspaceId
  if (always && workspaceId) await api.masking.addTerm(workspaceId, text, 'hide')
}
