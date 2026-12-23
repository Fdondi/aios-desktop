import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { DocumentContent } from '@aios/bridge-contract'
import { isFigure, plainText } from '@/lib/figures'

/**
 * The printed view (B5, D8): the document as the view shows it, on A4, in the template (D9).
 * Electron main prints this HTML in a hidden window with scripts off and no network, so it holds
 * no script and nothing from outside: a picture is a dashed box, as in the file.
 */

const PICTURE = 'Picture left out here. AIOS puts no pictures from outside into a document.'

const STYLE = `
@page { size: A4; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body { font-family: Arial, Helvetica, sans-serif; font-size: 10.5pt; line-height: 1.45; color: #16211b; }
h1.title { font-size: 20pt; margin: 0 0 4pt; font-weight: bold; }
p.subtitle { color: #666666; font-size: 9pt; margin: 0 0 10pt; }
hr.rule { border: 0; border-top: 1.5pt solid #1f5c46; margin: 0 0 16pt; }
h2 { font-size: 13pt; margin: 16pt 0 6pt; page-break-after: avoid; }
h3 { font-size: 11pt; margin: 12pt 0 4pt; page-break-after: avoid; }
p { margin: 0 0 7pt; }
ul, ol { margin: 0 0 7pt; padding-left: 18pt; }
li { margin: 0 0 2pt; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 10pt; font-size: 9.5pt; }
thead { display: table-header-group; }
tr { page-break-inside: avoid; }
th { background: #e8efe9; text-align: left; font-weight: bold; }
th, td { border: 0.75pt solid #c9d1cb; padding: 3pt 5pt; vertical-align: top; }
td.figure { text-align: end; }
code { font-family: Consolas, monospace; font-size: 9pt; }
pre { white-space: pre-wrap; font-size: 9pt; background: #f4f3ee; padding: 6pt; }
blockquote { margin: 0 0 7pt; padding-left: 9pt; border-left: 2pt solid #c9d1cb; color: #44514a; }
.picture { border: 1pt dashed #9aa59e; color: #5c6a62; padding: 8pt; margin: 6pt 0 10pt; text-align: center; font-size: 9pt; }
.sources { margin-top: 18pt; font-size: 9pt; }
`

const escape = (text: string) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

function markdown(text: string): string {
  return renderToStaticMarkup(
    createElement(ReactMarkdown, {
      remarkPlugins: [remarkGfm],
      components: {
        // No picture and no link leaves the page: a picture is the dashed box, a link its words.
        img: () => createElement('div', { className: 'picture' }, PICTURE),
        a: ({ children }) => createElement('span', null, children),
        // Figures line up on the right, as in the view and the Word file.
        td: ({ children }) => createElement('td', isFigure(plainText(children)) ? { className: 'figure' } : null, children),
      },
      children: text,
    }),
  )
}

function page(title: string, body: string, lang: string | null | undefined): string {
  const dir = lang && /^(ur|ar|fa|he)/.test(lang) ? 'rtl' : 'ltr'
  return `<!DOCTYPE html><html lang="${escape(lang ?? 'en')}" dir="${dir}"><head><meta charset="utf-8"><title>${escape(title)}</title><style>${STYLE}</style></head><body>${body}</body></html>`
}

/** An answer saved as a PDF (F1): the answer as it looks here. */
export function answerHtml(title: string, text: string): string {
  return page(title, markdown(text), null)
}

/** A document saved as a PDF (F8): title, the line with who it is for and the date, the green
 * rule, the sections under numbered headings, then the sources. */
export function documentHtml(content: DocumentContent, subtitle: string | null): string {
  const sections = content.sections
    .map((s, i) => `<h2>${i + 1} ${escape(s.title)}</h2>${markdown(s.text)}`)
    .join('')
  const sources = content.sources.length
    ? `<div class="sources"><h2>Sources</h2><ol>${content.sources.map((s) => `<li>${escape(s.title)}${s.place ? `, ${escape(s.place)}` : ''}</li>`).join('')}</ol></div>`
    : ''
  const head = `<h1 class="title">${escape(content.title)}</h1>${subtitle ? `<p class="subtitle">${escape(subtitle)}</p>` : ''}<hr class="rule">`
  return page(content.title, head + sections + sources, content.language)
}

const NOTES = /^\s*(?:speaker\s+)?notes?\s*[:\-–]\s*/i
/** Notes written on behind a point, on the same line: the file puts them with the notes too. */
const NOTES_BEHIND = /[ \t][*_]*(?:Speaker notes|Notes|NOTES)[*_]*[ \t]*:[*_]*/g

/** A slide's points and its speaker notes, as the file has them (D6). */
export function splitSlide(text: string): { body: string; notes: string } {
  const body: string[] = []
  const notes: string[] = []
  let inNotes = false
  for (const line of text.replace(NOTES_BEHIND, '\n\nNotes:').split('\n')) {
    if (NOTES.test(line)) {
      inNotes = true
      notes.push(line.replace(NOTES, ''))
    } else if (inNotes && line.trim() && !/^\s*[-*+]\s/.test(line)) notes.push(line)
    else {
      inNotes = false
      body.push(line)
    }
  }
  return { body: body.join('\n').trim(), notes: notes.join(' ').trim() }
}
