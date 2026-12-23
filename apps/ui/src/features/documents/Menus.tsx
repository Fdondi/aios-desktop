import { ChevronDown, Download, FilePlus, FileSpreadsheet, FileText, Presentation, X } from 'lucide-react'
import type { DocumentFileType, DocumentPick } from '@aios/bridge-contract'
import { cn } from '@/lib/cn'
import type { Message } from '@/lib/types'
import { Button, IconButton } from '@/components/ui/button'
import { Menu, MenuContent, MenuItem, MenuLabel, MenuSeparator, MenuTrigger, Tooltip } from '@/components/ui/overlays'
import { saveAnswer } from './saving'
import { useDocuments } from './store'

/** A table or a chart in an answer: only then is Excel offered (left out rather than greyed). */
export function hasTable(text: string): boolean {
  return /^\s*\|?.*\|.*\n\s*\|?\s*:?-{3,}/m.test(text) || /```chart/.test(text)
}

const KIND_ICON = { docx: FileText, pdf: FileText, xlsx: FileSpreadsheet, pptx: Presentation } as const

export function FileIcon({ type, className }: { type: DocumentFileType | 'presentation'; className?: string }) {
  const Icon = type === 'presentation' ? Presentation : KIND_ICON[type]
  return <Icon className={className} strokeWidth={1.75} aria-hidden />
}

/** A choice in Save as and Create a document: its name, and what it makes. */
function Choice({ icon, title, note, extension, onSelect }: { icon: React.ReactNode; title: string; note: string; extension?: string; onSelect: () => void }) {
  return (
    <MenuItem icon={icon} shortcut={extension} onSelect={onSelect}>
      <span className="flex flex-col">
        <span>{title}</span>
        <span className="text-xs text-ink-50">{note}</span>
      </span>
    </MenuItem>
  )
}

/** Save as under an answer (F1, design 1): Word, PDF, and Excel when it holds a table. */
export function SaveAsMenu({ message, compact }: { message: Message; compact?: boolean }) {
  const table = hasTable(message.content)
  return (
    <Menu>
      <Tooltip content="Save this answer as a file. No AI is used.">
        <MenuTrigger asChild>
          {compact ? (
            <IconButton label="Save as" size="sm">
              <Download />
            </IconButton>
          ) : (
            <Button size="sm" variant="ghost" leading={<Download className="size-3.5" />} trailing={<ChevronDown className="size-3.5 text-ink-50" />}>
              Save as
            </Button>
          )}
        </MenuTrigger>
      </Tooltip>
      <MenuContent align="start" className="w-[340px]">
        <MenuLabel>Save this answer as</MenuLabel>
        <Choice icon={<FileText />} title="Word document" note="Headings, lists and tables, ready to edit." extension=".docx" onSelect={() => void saveAnswer(message, 'docx')} />
        <Choice icon={<FileText />} title="PDF" note="As it looks here, ready to send or print." extension=".pdf" onSelect={() => void saveAnswer(message, 'pdf')} />
        {table && (
          <Choice icon={<FileSpreadsheet />} title="Excel workbook" note="The table, one sheet. Figures as written." extension=".xlsx" onSelect={() => void saveAnswer(message, 'xlsx')} />
        )}
        <MenuSeparator />
        <p className="px-2 pb-1.5 pt-1 text-2xs leading-4 text-ink-50">Made on this computer from the answer as shown. No AI is used, and nothing is sent.</p>
      </MenuContent>
    </Menu>
  )
}

export const PICK_WORDS: Record<DocumentPick, { label: string; placeholder: string; stop: string }> = {
  document: { label: 'Word document', placeholder: 'Say what the document is about', stop: 'Stop creating a Word document' },
  workbook: { label: 'Excel workbook', placeholder: 'Say what the workbook holds', stop: 'Stop creating an Excel workbook' },
  presentation: { label: 'Presentation', placeholder: 'Say what the presentation is about', stop: 'Stop creating a presentation' },
}

const chip = 'inline-flex h-5 shrink-0 items-center gap-1.5 rounded-full border px-2 text-2xs font-medium transition-colors duration-(--duration-micro) disabled:cursor-not-allowed disabled:opacity-60'

/** Create a document under the box (F3, design 18 and 19): a pick, then a chip with ✕. */
export function CreateDocumentButton({ conversationId, disabled }: { conversationId: string; disabled?: boolean }) {
  const pick = useDocuments((s) => s.pick[conversationId] ?? null)
  const setPick = useDocuments((s) => s.setPick)
  if (pick) {
    const Icon = pick === 'presentation' ? Presentation : pick === 'workbook' ? FileSpreadsheet : FileText
    return (
      <span className={cn(chip, 'border-green/25 bg-green-tint pr-0.5 text-green-dark')}>
        <Icon className="size-3" aria-hidden />
        {PICK_WORDS[pick].label}
        <button type="button" aria-label={PICK_WORDS[pick].stop} onClick={() => setPick(conversationId, null)} className="inline-flex size-4 items-center justify-center rounded-full text-green-dark hover:bg-green/10">
          <X className="size-3" />
        </button>
      </span>
    )
  }
  return (
    <Menu>
      <MenuTrigger asChild disabled={disabled}>
        <button type="button" disabled={disabled} className={cn(chip, 'border-line bg-white text-ink-soft hover:border-line-strong hover:text-ink data-[state=open]:border-line-strong data-[state=open]:bg-paper-deep data-[state=open]:text-ink')}>
          <FilePlus className="size-3" aria-hidden />
          Create a document
          <ChevronDown className="size-3 text-ink-50" aria-hidden />
        </button>
      </MenuTrigger>
      <MenuContent align="start" side="top" className="w-[320px]">
        <MenuLabel>Create a document</MenuLabel>
        <Choice icon={<FileText />} title="Word document" note="A report, letter or minutes. Saves as Word or PDF." onSelect={() => setPick(conversationId, 'document')} />
        <Choice icon={<FileSpreadsheet />} title="Excel workbook" note="Tables and charts. Saves as Excel." onSelect={() => setPick(conversationId, 'workbook')} />
        <Choice icon={<Presentation />} title="Presentation" note="Slides with speaker notes. Saves as PowerPoint." onSelect={() => setPick(conversationId, 'presentation')} />
        <MenuSeparator />
        <p className="px-2 pb-1.5 pt-1 text-2xs leading-4 text-ink-50">Or ask in your own words, such as “Make slides for Monday”.</p>
      </MenuContent>
    </Menu>
  )
}
