import { useEffect, useMemo, useState } from 'react'
import { ChevronDown, Download, Loader2, X } from 'lucide-react'
import type { DocumentContent, WrittenDocument } from '@aios/bridge-contract'
import { bridge } from '@/bridge'
import { cn } from '@/lib/cn'
import { pluralise } from '@/lib/format'
import { Badge } from '@/components/ui/chips'
import { Button, IconButton } from '@/components/ui/button'
import { Markdown } from '@/features/chat/Markdown'
import { FileIcon } from './Menus'
import { VersionMenu } from './Cards'
import { splitSlide } from './print'
import { saveCopy, titleLine } from './saving'
import { FILE_WORDS, useDocuments } from './store'

/**
 * The view beside the conversation (F7, design 7, 9, 17, 21): the document as the file will be,
 * read from the encrypted store. While it is written, the part being written shows its words as
 * they come (F5), and the parts not yet written say so.
 */

const WORDS_A_PAGE = 450
const PICTURE = 'Picture left out here. AIOS puts no pictures from outside into a document.'
const RTL = /^(ur|ar|fa|he)/

/** A picture in the text becomes the dashed box the file has (B13). */
const withPictureBoxes = (text: string) => text.replace(/!\[[^\]]*\]\([^)]*\)/g, `\n\n> ${PICTURE}\n\n`)

export function DocumentView() {
  const view = useDocuments((s) => s.view)
  const doc = useDocuments((s) => (view ? s.docs[view.documentId] : undefined))
  const progress = useDocuments((s) => (view ? s.progress[view.documentId] : undefined))
  const running = useDocuments((s) => (view && doc ? s.running[doc.conversation_id] : null))
  const close = useDocuments((s) => s.close)
  const open = useDocuments((s) => s.open)
  const [content, setContent] = useState<DocumentContent | null>(null)
  const [failed, setFailed] = useState(false)
  const version = view?.version ?? null
  const writing = !!doc && (doc.status === 'writing' || running?.documentId === doc.id)
  const stamp = `${doc?.id}|${version ?? doc?.version}|${doc?.written}|${doc?.status}|${doc?.updated_at}`

  useEffect(() => {
    if (!view) return
    let live = true
    setFailed(false)
    bridge()
      .documents.content(view.documentId, version ?? undefined)
      .then((c) => live && setContent(c))
      .catch(() => live && setFailed(true))
    return () => {
      live = false
    }
    // The stamp changes when a section is finished or a version is added.
  }, [view, version, stamp])

  if (!view || !doc) return null
  const total = Math.max(doc.sections, doc.plan.length)
  const unfinished = doc.status === 'stopped' || doc.status === 'failed'
  const part = doc.kind === 'presentation' ? 'slide' : 'section'
  const l = doc.left_out
  // A change (F10) leaves this version finished: it says which part is written again, and can be saved.
  const changing = writing && doc.status !== 'writing' && running?.mode === 'change'
  const again = progress?.section ?? progress?.changing?.sections[0]?.number
  const subline = changing
    ? `${FILE_WORDS[doc.file_type]} · ${pluralise(total, part)} · ${progress?.changing?.op === 'add' ? `a new ${part} being written` : again ? `${part} ${again} being written again` : 'the change being written'}`
    : writing
    ? `${FILE_WORDS[doc.file_type]} · ${doc.written} of ${pluralise(total, part)} written · ${part} ${Math.min(doc.written + 1, total)} being written`
    : unfinished
      ? `${FILE_WORDS[doc.file_type]} · Not finished · ${doc.written} of ${pluralise(total, part)} written`
      : doc.file_type === 'xlsx'
        ? `Excel workbook · sheet 1 of ${content?.sheets?.length ?? doc.workbook?.sheets ?? 1} · header row frozen, with a filter`
        : doc.kind === 'presentation'
          ? `Presentation · ${pluralise(doc.sections, 'slide')} · 16:9 · speaker notes under each slide`
          : [
              FILE_WORDS[doc.file_type],
              pluralise(doc.sections, 'section'),
              `about ${pluralise(Math.max(1, doc.pages), 'page')}`,
              l.library_documents > 0 && `written from ${pluralise(l.library_documents, 'library document')}`,
              l.pictures > 0 && `${pluralise(l.pictures, 'picture')} left out`,
            ]
              .filter(Boolean)
              .join(' · ')

  return (
    <aside className="flex min-h-0 w-[min(520px,52%)] shrink-0 flex-col border-l border-line bg-paper-deep" aria-label={`Document: ${doc.title}`}>
      <div className="flex h-11 shrink-0 items-center gap-2 border-b border-line-soft bg-white pl-4 pr-2">
        <FileIcon type={doc.kind === 'presentation' ? 'presentation' : doc.file_type} className="size-4 shrink-0 text-green" />
        <h2 className="min-w-0 truncate text-sm font-medium text-ink">{doc.title}</h2>
        <VersionMenu doc={doc} shown={version ?? doc.version} onOpen={(n) => open(doc.conversation_id, doc.id, n)} />
        {writing && (
          <Badge tone="green" className="ms-1" icon={<Loader2 className="animate-spin" />}>
            Writing
          </Badge>
        )}
        {unfinished && !writing && (
          <Badge tone="brass" className="ms-1">
            Not finished
          </Badge>
        )}
        <div className="ms-auto flex shrink-0 items-center gap-1">
          <Button size="sm" variant="secondary" leading={<Download className="size-3.5" />} disabled={writing && !changing} onClick={() => void saveCopy(doc, undefined, version ?? undefined)}>
            Save a copy
          </Button>
          <IconButton label="Close the document" size="sm" onClick={close}>
            <X />
          </IconButton>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-1.5 border-b border-line-soft bg-white px-4 py-1.5 text-2xs leading-4 text-ink-50">{subline}</div>
      {failed ? (
        <p className="p-6 text-sm text-ink-50">This document could not be read. It may have been deleted.</p>
      ) : !content ? (
        <p className="p-6 text-sm text-ink-50">Opening…</p>
      ) : doc.file_type === 'xlsx' ? (
        <Workbook content={content} />
      ) : doc.kind === 'presentation' ? (
        <Slides doc={doc} content={content} live={writing ? (progress?.text ?? '') : null} section={view.section ?? null} />
      ) : (
        <Pages doc={doc} content={content} live={writing ? (progress?.text ?? '') : null} section={view.section ?? null} />
      )}
    </aside>
  )
}

/* ------------------------------------------------------------------ Word: A4 pages */

interface Block {
  number?: number
  heading: string | null
  text: string | null
  state: 'written' | 'live' | 'waiting' | 'missing'
  words: number
  sources?: string[]
}

/** Read in the writing card (F5): the view opens at that section. */
function useJumpTo(section: number | null, ready: boolean) {
  useEffect(() => {
    if (!section || !ready) return
    document.getElementById(`doc-part-${section}`)?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }, [section, ready])
}

function Pages({ doc, content, live, section }: { doc: WrittenDocument; content: DocumentContent; live: string | null; section: number | null }) {
  const rtl = RTL.test(content.language ?? doc.language ?? '')
  const unfinished = doc.status === 'stopped' || doc.status === 'failed'
  const plan = content.plan?.length ? content.plan : doc.plan
  // Every planned section has its place: written, being written, or not written yet.
  const blocks = useMemo<Block[]>(() => {
    const out: Block[] = []
    const total = Math.max(plan.length, content.sections.length)
    for (let i = 0; i < total; i++) {
      const written = content.sections[i]
      const title = written?.title ?? plan[i]?.title ?? ''
      const heading = `${i + 1} ${title}`
      if (written) out.push({ number: i + 1, heading, text: withPictureBoxes(written.text), state: 'written', words: written.text.split(/\s+/).length + 20 })
      else if (live !== null && i === content.sections.length) out.push({ number: i + 1, heading, text: live, state: 'live', words: live.split(/\s+/).length + 20 })
      else out.push({ number: i + 1, heading, text: null, state: live !== null ? 'waiting' : unfinished ? 'missing' : 'waiting', words: 40 })
    }
    if (content.sources.length && live === null) out.push({ heading: 'Sources', text: '', sources: content.sources.map((s, i) => `${i + 1} ${s.title}${s.place ? `, ${s.place}` : ''}`), state: 'written', words: content.sources.length * 12 })
    return out
  }, [plan, content, live, unfinished])
  // Pages of about 450 words, as the backend counts them; a section starts a page when it would not fit.
  const pages = useMemo(() => {
    const out: Block[][] = [[]]
    let used = 60
    for (const b of blocks) {
      if (used + b.words > WORDS_A_PAGE && out[out.length - 1].length) {
        out.push([])
        used = 0
      }
      out[out.length - 1].push(b)
      used += b.words
    }
    return out
  }, [blocks])
  const subtitle = titleLine(content.audience ?? doc.audience, content.created_at ?? doc.created_at, doc.language)
  useJumpTo(section, true)

  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-6 py-6">
      {pages.map((page, n) => (
        <article key={n} dir={rtl ? 'rtl' : undefined} className={cn('dv dv-sheet', rtl && 'doc-rtl')}>
          {n === 0 && (
            <header>
              <h1 className="dv-title">{content.title}</h1>
              <p className="dv-sub">{subtitle}</p>
            </header>
          )}
          {page.map((b, i) => (
            <section key={i} id={b.number ? `doc-part-${b.number}` : undefined} className="scroll-mt-4">
              {b.heading && <h2 className={cn('dv-h', b.state !== 'written' && b.state !== 'live' && 'dv-h-waiting')}>{b.heading}</h2>}
              {b.sources ? (
                b.sources.map((line, k) => (
                  <p key={k} className="dv-src">
                    {line}
                  </p>
                ))
              ) : b.text !== null ? (
                <div className={cn(b.state === 'live' && 'dv-caret')}>
                  <Markdown content={b.text} className="dv-text" />
                </div>
              ) : (
                <p className="dv-wait">{b.state === 'missing' ? 'Not written. Continue writes it.' : 'Not written yet.'}</p>
              )}
            </section>
          ))}
          <div className="dv-pn">{n + 1}</div>
        </article>
      ))}
    </div>
  )
}

/* ------------------------------------------------------------------ Excel: the sheets */

const COLUMNS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'

function Workbook({ content }: { content: DocumentContent }) {
  const sheets = content.sheets ?? []
  const [at, setAt] = useState(0)
  const sheet = sheets[Math.min(at, sheets.length - 1)]
  const width = sheet ? Math.max(...sheet.rows.map((r) => r.length), 1) : 1
  const kept = sheet?.rows.flat().find((c) => c.kind === 'kept')
  const percent = sheet?.rows.flat().find((c) => c.kind === 'percent')
  // An empty column and empty rows after the table, as a sheet has.
  const columns = Math.max(width + 1, 5)
  const rows = sheet ? Math.max(sheet.rows.length + 4, 14) : 14
  const readings = kept ? twoReadings(kept.text) : null
  return (
    <>
      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-6">
        <div className="overflow-x-auto rounded-md border border-line bg-white">
          <table className="xl-sheet min-w-full">
            <thead>
              <tr>
                <th className="xl-edge" style={{ width: 30 }} />
                {Array.from({ length: columns }, (_, i) => (
                  <th key={i} className="xl-edge">
                    {COLUMNS[i] ?? i + 1}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Array.from({ length: rows }, (_, r) => (
                <tr key={r}>
                  <td className="xl-edge">{r + 1}</td>
                  {Array.from({ length: columns }, (_, c) => {
                    const cell = sheet?.rows[r]?.[c]
                    return (
                      <td key={c} className={cn(cell?.kind === 'header' && 'xl-header', (cell?.kind === 'number' || cell?.kind === 'percent') && 'xl-number', cell?.kind === 'kept' && 'xl-kept')}>
                        {cell?.text ?? ''}
                        {cell?.kind === 'header' && <ChevronDown className="float-right ml-1.5 mt-1 size-3 text-ink-50" aria-hidden />}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {kept && (
          <div className="mt-3 flex items-start gap-2 rounded-lg border border-brass/40 bg-brass-soft px-3 py-2 text-xs leading-4.5 text-ink-soft">
            <span className="mt-1 size-0 shrink-0 border-r-8 border-t-8 border-r-transparent border-t-brass" aria-hidden />
            <span>
              <span className="font-medium text-ink">Kept as text, exactly as written.</span> {kept.text} could {readings ? `mean ${readings[0]} or ${readings[1]}` : 'be read more than one way'}, so it does not become a number.
              {percent && ` The ${percent.text} is a number, shown as a percentage.`}
            </span>
          </div>
        )}
      </div>
      <div className="flex shrink-0 items-center gap-1 overflow-x-auto border-t border-line bg-white px-2 py-1 text-xs">
        {sheets.map((s, i) => (
          <button key={s.name} type="button" aria-pressed={i === at} onClick={() => setAt(i)} className={cn('shrink-0 rounded-sm border px-2 py-0.5', i === at ? 'border-line bg-paper-raised font-medium text-green-dark' : 'border-transparent text-ink-50 hover:text-ink')}>
            {s.name}
          </button>
        ))}
      </div>
    </>
  )
}

/** "€184,200" is 184200 in English and 184.2 in Italian: the two ways it could be read. */
export function twoReadings(text: string): [string, string] | null {
  const m = /^[^\d]*(\d{1,3})[.,](\d{3})[^\d]*$/.exec(text)
  if (!m) return null
  return [`${m[1]}${m[2]}`, String(Number(`${m[1]}.${m[2]}`))]
}

/* ------------------------------------------------------------------ PowerPoint: the slides */

function Slides({ doc, content, live, section }: { doc: WrittenDocument; content: DocumentContent; live: string | null; section: number | null }) {
  useJumpTo(section, true)
  const rtl = RTL.test(content.language ?? doc.language ?? '')
  const plan = content.plan?.length ? content.plan : doc.plan
  const total = Math.max(plan.length, content.sections.length)
  const unfinished = doc.status === 'stopped' || doc.status === 'failed'
  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-6 py-6">
      {Array.from({ length: total }, (_, i) => {
        const written = content.sections[i]
        const text = written?.text ?? (live !== null && i === content.sections.length ? live : null)
        const { body, notes } = text !== null ? splitSlide(text) : { body: '', notes: '' }
        const title = written?.title ?? plan[i]?.title ?? ''
        return (
          <div key={i} id={`doc-part-${i + 1}`} className="scroll-mt-4">
            <div className="mb-1.5 flex items-center justify-between text-2xs text-ink-50">
              <span className="font-mono tabular">
                Slide {i + 1} of {total}
              </span>
            </div>
            <div dir={rtl ? 'rtl' : undefined} className={cn('sl', !notes && 'mb-4.5', rtl && 'doc-rtl')}>
              <span className="sl-bar" aria-hidden />
              <h3 className={cn('sl-t', text === null && 'dv-h-waiting')}>{title}</h3>
              <div className={cn('sl-b', i === 0 && body && !/^\s*([-*+]|\d+\.|\||```)/m.test(body) && 'sl-b-first', text !== null && written === undefined && 'dv-caret')}>
                {text === null ? <p className="dv-wait">{unfinished ? 'Not written. Continue writes it.' : 'Not written yet.'}</p> : <Markdown content={withPictureBoxes(body)} className="dv-text" />}
              </div>
              <span className="sl-n">{i + 1}</span>
            </div>
            {notes && (
              <p dir={rtl ? 'rtl' : undefined} className="sl-notes">
                <span className="label-mono me-1.5">Notes</span>
                {notes}
              </p>
            )}
          </div>
        )
      })}
    </div>
  )
}
