import { useExtras } from '@/lib/extras'
import type { ModelPrice, ProviderPrices } from '@/lib/types'

/** The monthly spending limits offered when linking, in US dollars. `null` is no limit. */
export const LIMIT_CHOICES: Array<{ value: string; amount: number | null; label: string }> = [
  { value: 'none', amount: null, label: 'No limit' },
  { value: '10', amount: 10, label: '$10' },
  { value: '25', amount: 25, label: '$25' },
  { value: '50', amount: 50, label: '$50' },
]

export const DEFAULT_LIMIT = '25'

/** The choice that matches a limit already set, or null when it is none of them. */
export function limitChoice(amount: number | null): string | null {
  return LIMIT_CHOICES.find((c) => c.amount === amount)?.value ?? null
}

/** A provider's list prices from the backend's dated price list; undefined until it has loaded. */
export function useProviderPrices(id: string | undefined): ProviderPrices | undefined {
  return useExtras((s) => (id ? s.priceList?.providers.find((p) => p.id === id) : undefined))
}

/** The model a row shows the price of (null: no list price, as for Perplexity). */
export function headlineModel(prices: ProviderPrices | undefined): ModelPrice | null {
  if (!prices?.headline) return null
  return prices.models.find((m) => m.id === prices.headline) ?? null
}

/** "2 December 2026" from "2026-12-02". */
export function checkedOn(date: string): string {
  const [y, m, d] = date.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })
}
