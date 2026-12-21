import { ChevronRight, Shield, ShieldCheck } from 'lucide-react'
import type { MaskPreview } from '@aios/bridge-contract'
import { Button } from '@/components/ui/button'
import { Callout } from '@/components/ui/feedback'
import { countChips, details } from './words'

/**
 * What will be hidden, inside the question AIOS already asks before a message goes to a cloud
 * model ("Allow once"), or before a whole conversation moves there. One press still sends;
 * Review is there for anyone who wants to look.
 */
export function MaskSummary({ preview, target, onReview, move, backIn = 'the answer' }: { preview: MaskPreview; /** "Claude" */ target: string; onReview: () => void; /** Moving a whole conversation. */ move?: boolean; /** Where the real details go back: "the plan and the document" for a document. */ backIn?: string }) {
  const chips = countChips(preview.counts)
  const example = preview.details.find((d) => d.key)?.key
  const anything = preview.hidden > 0 || preview.sent > 0
  return (
    <div>
      {preview.password && (
        <Callout tone="caution" compact className="mb-3" title="A password was found">
          Passwords and keys are always hidden and cannot be sent. It is safer to keep them out of a chat.
        </Callout>
      )}
      {anything ? (
        <div className="rounded-lg border border-green/25 bg-green-wash px-3.5 py-3">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="size-4 shrink-0 text-green" strokeWidth={2} aria-hidden />
            <span className="min-w-0 flex-1 text-sm font-medium text-ink">
              {details(preview.hidden)} {move ? 'in this conversation ' : ''}will be hidden
            </span>
            <Button variant="secondary" size="sm" trailing={<ChevronRight className="size-3.5 text-ink-50" />} onClick={onReview}>
              Review
            </Button>
          </div>
          {(chips.length > 0 || preview.sent > 0) && (
            <div className="mt-2 flex flex-wrap gap-1.5 pl-6.5">
              {chips.map((chip) => (
                <span key={chip} className="inline-flex h-5 items-center gap-1 rounded-sm border border-transparent bg-green-tint px-1.5 text-2xs font-medium leading-none whitespace-nowrap text-green-dark">
                  {chip}
                </span>
              ))}
              {preview.sent > 0 && (
                <span className="inline-flex h-5 items-center gap-1 rounded-sm border border-brass/40 bg-brass-soft px-1.5 text-2xs font-medium leading-none whitespace-nowrap text-brass-text">
                  {preview.sent} sent as {preview.sent === 1 ? 'it is' : 'they are'}
                </span>
              )}
            </div>
          )}
          {example && (
            <p className="mt-2 pl-6.5 text-xs leading-4.5 text-ink-soft">
              {target} gets placeholders such as <span className="font-mono">[{example}]</span>. AIOS puts the real details back in {backIn}, on this computer.
            </p>
          )}
        </div>
      ) : (
        <div className="rounded-lg border border-line bg-paper px-3.5 py-3">
          <div className="flex items-center gap-2.5">
            <Shield className="size-4 shrink-0 text-ink-50" strokeWidth={2} aria-hidden />
            <span className="min-w-0 flex-1 text-sm font-medium text-ink">No private details found</span>
          </div>
          <p className="mt-2 pl-6.5 text-xs leading-4.5 text-ink-soft">
            AIOS hides the private details it recognises. If the {move ? 'conversation' : 'message'} holds something private, press Stay on this computer.
          </p>
        </div>
      )}
    </div>
  )
}
