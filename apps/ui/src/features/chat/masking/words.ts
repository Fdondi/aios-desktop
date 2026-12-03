import { Building2, Cake, CreditCard, FileKey, Globe, HeartPulse, IdCard, KeyRound, Landmark, Mail, MapPin, MapPinHouse, Phone, ShieldPlus, UserRound, type LucideIcon } from 'lucide-react'

/**
 * Plain words for each kind of private detail (prompt masking): what one is called in Review
 * ("Name · sent as [PERSON_1]"), how many are counted ("2 names"), and its icon.
 */
interface Kind {
  one: string
  many: string
  /** "Name", "Email": the line under a detail in Review. */
  label: string
  icon: LucideIcon
}

const KINDS: Record<string, Kind> = {
  PERSON: { one: 'name', many: 'names', label: 'Name', icon: UserRound },
  EMAIL: { one: 'email', many: 'emails', label: 'Email', icon: Mail },
  PHONE: { one: 'phone', many: 'phones', label: 'Phone', icon: Phone },
  ADDRESS: { one: 'address', many: 'addresses', label: 'Address', icon: MapPinHouse },
  IBAN: { one: 'bank account', many: 'bank accounts', label: 'Bank account', icon: Landmark },
  BANK_ACCOUNT: { one: 'bank account', many: 'bank accounts', label: 'Bank account', icon: Landmark },
  CARD: { one: 'payment card', many: 'payment cards', label: 'Payment card', icon: CreditCard },
  ID_NUMBER: { one: 'ID number', many: 'ID numbers', label: 'ID number', icon: IdCard },
  DATE_OF_BIRTH: { one: 'date of birth', many: 'dates of birth', label: 'Date of birth', icon: Cake },
  PASSWORD: { one: 'password', many: 'passwords', label: 'Password', icon: KeyRound },
  SECRET: { one: 'key', many: 'keys', label: 'Key or token', icon: FileKey },
  URL: { one: 'web address', many: 'web addresses', label: 'Web address', icon: Globe },
  IP_ADDRESS: { one: 'IP address', many: 'IP addresses', label: 'IP address', icon: Globe },
  COMPANY: { one: 'company name', many: 'company names', label: 'Company', icon: Building2 },
  PLACE: { one: 'place', many: 'places', label: 'Place', icon: MapPin },
  HEALTH: { one: 'health detail', many: 'health details', label: 'Health detail', icon: HeartPulse },
  TERM: { one: 'word you hide', many: 'words you hide', label: 'Hidden by you', icon: ShieldPlus },
}

const OTHER: Kind = { one: 'detail', many: 'details', label: 'Detail', icon: ShieldPlus }

export const kindOf = (category: string | null | undefined): Kind => KINDS[category ?? ''] ?? OTHER

/** "2 names", "1 email". */
export function countWords(category: string, n: number): string {
  const kind = kindOf(category)
  return `${n} ${n === 1 ? kind.one : kind.many}`
}

/** The counts in the order the design lists them: names first, then contact details. */
const ORDER = ['PASSWORD', 'SECRET', 'PERSON', 'EMAIL', 'PHONE', 'ADDRESS', 'IBAN', 'BANK_ACCOUNT', 'CARD', 'ID_NUMBER', 'DATE_OF_BIRTH', 'URL', 'IP_ADDRESS', 'COMPANY', 'PLACE', 'HEALTH', 'TERM']

const rank = (category: string) => {
  const at = ORDER.indexOf(category)
  return at < 0 ? ORDER.length : at
}

export function countChips(counts: Record<string, number>): string[] {
  // Bank accounts and IBAN are one kind for the person.
  const merged: Record<string, number> = {}
  for (const [category, n] of Object.entries(counts)) {
    const key = category === 'BANK_ACCOUNT' ? 'IBAN' : category
    merged[key] = (merged[key] ?? 0) + n
  }
  return Object.entries(merged)
    .filter(([, n]) => n > 0)
    .sort(([a], [b]) => rank(a) - rank(b))
    .map(([category, n]) => countWords(category, n))
}

/** "4 details", "1 detail". */
export const details = (n: number) => `${n} ${n === 1 ? 'detail' : 'details'}`
