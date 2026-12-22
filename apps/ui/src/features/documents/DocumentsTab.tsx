import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { ArrowUpRight, Download, History, Info, MoreHorizontal, PanelRightOpen, Trash2 } from 'lucide-react'
import type { WrittenDocument } from '@aios/bridge-contract'
import { bridge } from '@/bridge'
import { cn } from '@/lib/cn'
import { formatTime, pluralise } from '@/lib/format'
import { Badge } from '@/components/ui/chips'
import { Button, IconButton } from '@/components/ui/button'
import { EmptyState } from '@/components/ui/feedback'
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from '@/components/ui/overlays'
import { DeleteDocumentDialog, KindTile } from './Cards'
import { saveCopy } from './saving'
import { FILE_WORDS, useDocuments } from './store'

/** A project's documents, newest first (F14). The count on the tab comes from the same list. */
export function useProjectDocuments(projectId: string | undefined): WrittenDocument[] | null {
  const [list, setList] = useState<WrittenDocument[] | null>(null)
  // Reload when any document changes: written, changed, deleted.
  const stamp = useDocuments((s) =>
    Object.values(s.docs)
      .map((d) => `${d.id}:${d.version}:${d.status}:${d.written}`)
      .join('|'),
  )
  useEffect(() => {
    if (!projectId) return
    let live = true
    bridge()
      .documents.forProject(projectId)
      .then((docs) => {
        if (!live) return
        setList(docs)
        useDocuments.setState((s) => {
          const all = { ...s.docs }
          for (const d of docs) if (!all[d.id] || all[d.id].updated_at <= d.updated_at) all[d.id] = d
          return { docs: all }
        })
      })
      .catch(() => live && setList([]))
    return () => {
      live = false
    }
  }, [projectId, stamp])
  return list
}

function when(iso: string): string {
  const d = new Date(iso)
  const today = new Date()
  if (d.toDateString() === today.toDateString()) return `Today, ${formatTime(iso)}`
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', ...(d.getFullYear() !== today.getFullYear() ? { year: 'numeric' } : {}) })
}

function line(doc: WrittenDocument): React.ReactNode {
  const unfinished = doc.status === 'stopped' || doc.status === 'failed'
  const total = Math.max(doc.sections, doc.plan.length)
  const part = doc.kind === 'presentation' ? 'slide' : 'section'
  const rest =
    doc.status === 'plan'
      ? `${FILE_WORDS[doc.file_type]} · plan, not written yet`
      : unfinished
        ? `${FILE_WORDS[doc.file_type]} · ${doc.written} of ${pluralise(total, part)} written`
        : doc.kind === 'presentation'
          ? `Presentation · ${pluralise(doc.sections, 'slide')}`
          : doc.file_type === 'xlsx'
            ? `Excel workbook · ${pluralise(doc.workbook?.tables ?? 1, 'table')}`
            : doc.sections > 1
              ? `${FILE_WORDS[doc.file_type]} · ${pluralise(doc.sections, 'section')} · about ${pluralise(Math.max(1, doc.pages), 'page')}`
              : `${FILE_WORDS[doc.file_type]} · ${pluralise(Math.max(1, doc.pages), 'page')}`
  return (
    <>
      {unfinished && <span className="font-medium text-brass-text">Not finished · </span>}
      {rest}
    </>
  )
}

const ROW = 'grid items-center gap-x-4 px-4'
const COLUMNS = '40px minmax(0,1fr) 120px 210px 176px'

export function DocumentsTab() {
  const { projectId } = useParams()
  const docs = useProjectDocuments(projectId)
  const navigate = useNavigate()
  const open = useDocuments((s) => s.open)
  const [del, setDel] = useState<WrittenDocument | null>(null)
  const openIt = (doc: WrittenDocument, version?: number) => {
    open(doc.conversation_id, doc.id, version ?? null)
    navigate(`/projects/${projectId}/c/${doc.conversation_id}`)
  }
  return (
    <div className="scroll-stable min-h-0 flex-1 overflow-y-auto">
      <div className="flex w-full max-w-[64rem] animate-fade flex-col gap-5 px-5 py-7">
        <div>
          <h2 className="text-lg font-semibold leading-7 text-ink">Documents</h2>
          <p className="mt-0.5 max-w-2xl text-sm leading-5 text-ink-soft">Written in this project’s conversations, newest first. Each stays encrypted in AIOS until you save a copy.</p>
        </div>
        {docs === null ? null : docs.length === 0 ? (
          <EmptyState title="No documents yet" description="Ask for a document in a conversation, such as “Write this up as a report for the board”, or use Create a document under the message box." />
        ) : (
          <div className="overflow-hidden rounded-xl border border-line bg-white">
            <div className={cn(ROW, 'border-b border-line bg-paper-raised py-2')} style={{ gridTemplateColumns: COLUMNS }}>
              <span />
              <span className="label-mono">Document</span>
              <span className="label-mono">Changed</span>
              <span className="label-mono">Conversation</span>
              <span />
            </div>
            <ul>
              {docs.map((doc) => (
                <li key={doc.id} className={cn(ROW, 'border-b border-line-soft py-3 last:border-b-0')} style={{ gridTemplateColumns: COLUMNS }}>
                  <KindTile type={doc.kind === 'presentation' ? 'presentation' : doc.file_type} />
                  <div className="min-w-0">
                    <div className="flex min-w-0 items-center gap-2">
                      <span className="truncate text-sm font-semibold leading-5 text-ink" title={doc.title}>
                        {doc.title}
                      </span>
                      <Badge tone="neutral">Version {doc.version}</Badge>
                    </div>
                    <div className="truncate text-xs leading-4.5 text-ink-50">{line(doc)}</div>
                  </div>
                  <div className="text-xs leading-4.5 text-ink-50 tabular">{when(doc.updated_at)}</div>
                  <button
                    type="button"
                    onClick={() => navigate(`/projects/${projectId}/c/${doc.conversation_id}`)}
                    className="inline-flex min-w-0 max-w-full items-center gap-1 justify-self-start rounded-xs text-sm leading-5 text-ink-soft underline decoration-line-strong underline-offset-4 transition-colors duration-(--duration-micro) hover:text-green hover:decoration-green"
                  >
                    <span className="truncate">{doc.conversation_title}</span>
                    <ArrowUpRight className="size-3 shrink-0" aria-hidden />
                  </button>
                  <div className="flex items-center justify-end gap-1">
                    <Button size="sm" variant="secondary" leading={<PanelRightOpen className="size-3.5" />} onClick={() => openIt(doc)}>
                      Open
                    </Button>
                    <IconButton label={`Save a copy of ${doc.title}`} size="sm" disabled={doc.status === 'plan' || doc.status === 'writing'} onClick={() => void saveCopy(doc)}>
                      <Download />
                    </IconButton>
                    <Menu>
                      <MenuTrigger asChild>
                        <IconButton label={`More for ${doc.title}`} size="sm">
                          <MoreHorizontal />
                        </IconButton>
                      </MenuTrigger>
                      <MenuContent align="end" className="w-[220px]">
                        <MenuItem icon={<History />} onSelect={() => openIt(doc)}>
                          Versions
                        </MenuItem>
                        <MenuSeparator />
                        <MenuItem destructive icon={<Trash2 />} onSelect={() => setDel(doc)}>
                          Delete
                        </MenuItem>
                      </MenuContent>
                    </Menu>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}
        <p className="flex items-start gap-2 text-xs leading-4.5 text-ink-50">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          <span>Deleting a conversation deletes its documents. Copies you saved stay where you saved them.</span>
        </p>
      </div>
      {del && <DeleteDocumentDialog doc={del} open onOpenChange={(o) => !o && setDel(null)} />}
    </div>
  )
}
