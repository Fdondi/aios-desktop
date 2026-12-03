import { Check, ExternalLink, KeyRound, MapPin } from 'lucide-react'
import { cn } from '@/lib/cn'
import { api } from '@/lib/api'
import { RESOURCE_KIND_ICON, RESOURCE_LOGO } from '@/assets/icons'
import type { ProviderPrices, ResourceEntry } from '@/lib/types'
import { formatUsd } from '@/data/resources'
import { DrawnCheck } from '@/features/settings/shared'
import { headlineModel, useProviderPrices } from './words'

/* ---------------- Kind tile ---------------- */

/** The logo of the product behind a resource, on a white soft square. */
export function KindTile({ resource, size = 'md', className }: { resource: ResourceEntry; size?: 'sm' | 'md'; className?: string }) {
  const src = RESOURCE_LOGO[resource.id] ?? RESOURCE_KIND_ICON[resource.kind]
  return (
    <span
      aria-hidden
      className={cn('flex shrink-0 items-center justify-center border border-line bg-white shadow-[0_1px_2px_rgba(22,33,27,0.06)]', size === 'sm' ? 'size-10 rounded-[11px]' : 'size-12 rounded-[13px]', className)}
    >
      <img src={src} alt="" draggable={false} className={size === 'sm' ? 'size-6' : 'size-7'} />
    </span>
  )
}

/* ---------------- Account and place ---------------- */

/** "Needs your Anthropic API key" and "Anthropic is based in the United States". */
export function AccountLine({ resource, className }: { resource: ResourceEntry; className?: string }) {
  return (
    <div className={cn('flex flex-wrap items-center gap-x-4 gap-y-1 text-xs leading-4.5 text-ink-50', className)}>
      <span className="inline-flex items-center gap-1">
        <KeyRound className="size-3 shrink-0" strokeWidth={2} aria-hidden />
        Needs your {resource.key}
      </span>
      <span className="inline-flex items-center gap-1">
        <MapPin className="size-3 shrink-0" strokeWidth={2} aria-hidden />
        {resource.provider} is based in {resource.based}
      </span>
    </div>
  )
}

/* ---------------- Prices ---------------- */

/** A provider's own page, opened in the browser by Electron main (only the providers' sites open). */
export function ProviderPage({ url, children }: { url: string; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={() => api.resources.openPage(url)}
      className="inline-flex items-center gap-1 rounded-xs font-medium text-ink-soft underline decoration-line-strong underline-offset-2 transition-colors duration-(--duration-micro) hover:text-green hover:decoration-green"
    >
      {children}
      <ExternalLink className="size-3 shrink-0" strokeWidth={2} aria-hidden />
    </button>
  )
}

/** What a row's note says under the price: the provider's own note, or which model the price is for. */
function priceNote(resource: ResourceEntry, prices: ProviderPrices): string | null {
  if (prices.note) return prices.note
  const model = headlineModel(prices)
  if (!model || model.name === resource.name) return null
  const more = prices.models.length - 1
  if (more <= 0) return `${model.name}.`
  return `${model.name}. ${more} more ${more === 1 ? 'model at another price' : 'models at other prices'}.`
}

/**
 * The provider's own list price in US dollars, per million tokens read and written, for the model
 * a conversation starts on. AIOS adds nothing, so there is one price and nothing crossed out.
 */
export function PriceLines({ resource, className }: { resource: ResourceEntry; className?: string }) {
  const prices = useProviderPrices(resource.id)
  if (!prices && resource.kind === 'video') {
    return (
      <div className={className}>
        <p className="text-sm leading-5 text-ink">{resource.provider} bills you for each video.</p>
        <p className="mt-1 text-xs leading-4.5 text-ink-50">AIOS has no list price for this one.</p>
      </div>
    )
  }
  if (!prices) return <div className={className} />
  const model = headlineModel(prices)
  const page = (
    <ProviderPage url={prices.prices_url}>
      See {resource.short}&rsquo;s prices
    </ProviderPage>
  )
  if (!model) {
    return (
      <div className={className}>
        {prices.note && <p className="text-sm leading-5 text-ink">{prices.note}</p>}
        <p className="mt-1 text-xs leading-4.5 text-ink-50">AIOS has no list price for this one. {page}</p>
      </div>
    )
  }
  const note = priceNote(resource, prices)
  return (
    <ul className={cn('flex flex-col gap-1.5', className)} aria-label={`Prices for ${resource.name}`}>
      {[
        { price: model.price_in, unit: 'per million tokens read' },
        { price: model.price_out, unit: 'per million tokens written' },
      ].map((line) => (
        <li key={line.unit} className="grid grid-cols-[3.5rem_minmax(0,1fr)] items-baseline gap-x-2.5">
          <span className="text-right font-mono text-base font-medium tabular text-ink">{formatUsd(line.price)}</span>
          <span className="text-xs leading-5 text-ink-soft">{line.unit}</span>
        </li>
      ))}
      {note && <li className="pl-[4.125rem] text-xs leading-4.5 text-ink-50">{note}</li>}
      <li className="pl-[4.125rem] text-xs leading-4.5">{page}</li>
    </ul>
  )
}

/* ---------------- Linked mark ---------------- */

/** "Linked", with a tick that draws itself only when the link was made on this visit. */
export function LinkedMark({ drawn, className }: { drawn: boolean; className?: string }) {
  return (
    <span className={cn('inline-flex h-7 items-center gap-1.5 text-sm font-medium leading-5 text-green', className)}>
      {drawn ? <DrawnCheck /> : <Check className="size-4 shrink-0" strokeWidth={2} aria-hidden />}
      Linked
    </span>
  )
}
