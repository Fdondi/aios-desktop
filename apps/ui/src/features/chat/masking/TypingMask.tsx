import { useEffect, useState, type RefObject } from 'react'
import { RefreshCw, Shield, ShieldCheck } from 'lucide-react'
import type { MaskPreview } from '@aios/bridge-contract'
import { api } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Callout } from '@/components/ui/feedback'
import { details } from './words'

/** How long after the last key press AIOS looks for private details (names need a pause). */
const PAUSE_MS = 450

/**
 * While the person types a message for a cloud model, AIOS finds the private details in it on
 * this computer. Nothing is sent anywhere by this: it is the same check the send makes.
 */
export function useTypingMask(conversationId: string, text: string, active: boolean): MaskPreview | null {
  const [preview, setPreview] = useState<MaskPreview | null>(null)
  useEffect(() => {
    if (!active || !text.trim()) {
      setPreview(null)
      return
    }
    let stale = false
    const timer = window.setTimeout(async () => {
      const found = await api.masking.preview(conversationId, { scope: 'send', text })
      if (!stale) setPreview(found && found !== 'failed' && found.applies ? found : null)
    }, PAUSE_MS)
    return () => {
      stale = true
      window.clearTimeout(timer)
    }
  }, [conversationId, text, active])
  return preview
}

/**
 * The quiet green underline under each detail that will be hidden. It sits behind the message
 * box and repeats its text invisibly, so only the underlines show. Not a control.
 */
export function MaskUnderlay({ preview, text, scrollRef }: { preview: MaskPreview | null; text: string; scrollRef: RefObject<HTMLDivElement> }) {
  const segments = preview?.messages[0]?.segments ?? []
  // Only when the preview is of exactly this text: while typing it can be a moment behind.
  const original = segments.map((s) => s.original ?? s.text).join('')
  if (!segments.length || original !== text) return null
  return (
    <div ref={scrollRef} aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden whitespace-pre-wrap break-words px-4 pt-3 pb-1 text-md leading-6 text-transparent">
      {segments.map((s, i) =>
        s.action === 'hidden' || s.action === 'sent' ? (
          <span key={i} className={s.action === 'hidden' ? 'underline decoration-green/70 decoration-2 underline-offset-[5px]' : 'underline decoration-brass/70 decoration-2 underline-offset-[5px]'}>
            {s.original ?? s.text}
          </span>
        ) : (
          <span key={i}>{s.text}</span>
        ),
      )}
    </div>
  )
}

/** One line under the text: how many details will be hidden, with Review; or that none were found. */
export function MaskLine({ preview, failed, target, onReview }: { preview: MaskPreview | null; failed: boolean; /** "Claude" */ target: string; onReview: () => void }) {
  if (failed) {
    return (
      <div className="flex items-center gap-1.5 px-4 pb-2 text-xs leading-5 text-ink-50">
        <Shield className="size-3.5 shrink-0" strokeWidth={2} aria-hidden />
        <span className="font-medium">Not checked</span>
      </div>
    )
  }
  if (!preview) return null
  if (preview.hidden === 0 && preview.sent === 0) {
    return (
      <div className="flex items-center gap-1.5 px-4 pb-2 text-xs leading-5 text-ink-50">
        <Shield className="size-3.5 shrink-0" strokeWidth={2} aria-hidden />
        <span className="font-medium">No private details found</span>
      </div>
    )
  }
  return (
    <div className="flex items-center gap-1.5 px-4 pb-2 text-xs leading-5 text-green-dark">
      <ShieldCheck className="size-3.5 shrink-0" strokeWidth={2} aria-hidden />
      <span className="font-medium">
        {details(preview.hidden)} will be hidden from {target}
      </span>
      <span className="text-ink-50" aria-hidden>
        ·
      </span>
      <button type="button" onClick={onReview} className="font-medium text-ink-soft underline decoration-line-strong underline-offset-2 hover:text-ink">
        Review
      </button>
    </div>
  )
}

/** The check failed or took too long: nothing was sent, and there is no "send anyway". */
export function MaskFailed({ onRetry, onLocal }: { onRetry: () => void; onLocal: () => void }) {
  return (
    <Callout
      tone="deny"
      compact
      className="mb-3"
      title="AIOS could not check this message, so it did not send it"
      action={
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" size="sm" leading={<RefreshCw className="size-3.5" />} onClick={onRetry}>
            Try again
          </Button>
          <Button variant="ghost" size="sm" onClick={onLocal}>
            Answer on this computer
          </Button>
        </div>
      }
    >
      Nothing left this computer. Try again, or get the answer from the AI model on this computer.
    </Callout>
  )
}

