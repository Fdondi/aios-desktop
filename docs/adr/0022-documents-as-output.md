# ADR 0022 — Documents as output: the AI writes text, fixed code builds the file

**Status:** proposed · **Date:** 2026-12-17

**Context.** Until now an answer could only be copied. The spec "Documents as Output v1.0"
(D1–D7, F1–F14, R1–R14, B1–B14, C1–C20, T1–T20) lets a person save an answer as a Word, PDF or
Excel file with no AI (Save as), or ask in words for a document or a presentation that the AI
plans and then writes part by part. Files must open in Word, Excel and PowerPoint without a
repair message. They must not carry the name of the library that built them, and every figure
must be copied exactly as written (D7, R9).

**Decision.**
- **The AI writes text; fixed code builds the file (D1).** The model only writes Markdown. The
  new package `aios_backend/office/` turns it into a file: `blocks.py` reads the Markdown
  (markdown-it-py, commonmark plus tables and strikethrough, raw HTML dropped), and `word.py`,
  `excel.py` and `slides.py` build the files with python-docx, openpyxl and python-pptx.
  `office/` is a package of its own because backend apps cannot import each other (import-linter):
  `apps/documents` (Save as, Save a copy) and `apps/chat` (writing) both use it.
- **Figures stay as written (D7).** `office/cells.py` decides, cell by cell, whether a value is a
  number: leading zeros, codes, a single group like "1,100", more than 15 digits and anything that
  starts with = + @ stay text. A currency or a percent sign keeps its format. Excel is offered only
  when the answer has a table or a chart.
- **Our own templates, and clean properties.** `office/templates/aios.docx` and `aios.pptx` are
  made by `office/make_templates.py` (Arial, AIOS green headings, A4, 16:9). The files that ship
  with the libraries name their authors and an old Office version. `office/props.py` rewrites
  core.xml and app.xml in every file AIOS writes: the title, "AIOS" as the author, the
  description "Made with AIOS, an AI system." and the keyword "AI-generated" (R11). It drops the
  thumbnail and custom properties, and does the same for the workbook PowerPoint keeps inside a
  chart. PyInstaller ships the templates and the libraries' own data files
  (`build/pyinstaller/backend.spec`).
- **PDF is the printed view (D8, B5).** The desktop prints the document view with printToPDF in a
  hidden window with scripts off and no network. The backend only cleans the result with pypdf: no
  XMP, AIOS properties, bookmarks kept. There is no second PDF layout to keep in step.
- **A plan comes first (D4, B9).** A request for a document is first asked for a plan as one JSON
  object, checked by `writing.parse_plan`. A reply that does not parse is asked for once more;
  after the second try the window says so (`plan_unavailable`, C12). The model may answer that no
  file is wanted, and the message is then answered as usual. Nothing is written before the person
  presses Write. They can rename, reorder, add or cut parts (up to 20 sections or 40 slides).
- **Written in parts, kept in the encrypted database (B10, D5, R6).** One request per section, or
  four slides per request. Each part reads the plan and a 60-word note of each earlier part. Each
  finished part is committed at once to `document_versions` in chats.db (migration 0032). Stop
  keeps what is finished, and Continue writes only what is missing (C11). A change by asking writes
  only the part named and keeps the others word for word. It makes a new version; the last 10 are
  kept (C16, F11). Nothing is written to disk until the person picks a place with Save a copy.
- **The same rules as a message.** The requests go through the same masking, Allow once (asked once
  for the whole document, with the cost of every request, R4), the monthly limit (checked before
  each part, C14) and the gateway as an answer. A document written from My secure knowledge is
  written and changed only by the AI on this computer (C15, R5). Every request is recorded with
  its purpose (`document_plan`, `document_part`, `document_change`). Events carry ids, the kind,
  the file type and sizes, never a title or a word of the text (R12, T20).
- **A structured plan on the local engine.** `ChatRequest` in the gateway gains an optional
  `json_schema` field. Only the local engine receives it, as `response_format`, so the plan comes
  back as valid JSON. A linked model or the Company server never sees the field. This is an
  optional, versioned field: the gateway's existing semantics do not change.

**Consequences.**
- Three new dependencies already in the lock file (python-docx, openpyxl, python-pptx) and one
  new one, markdown-it-py.
- The gateway change and the new templates touch security-relevant paths and need the technical
  reviewer.
- The window follows the 36-screen design in the same pull request: `apps/ui/src/features/documents/`
  (Save as and Create a document menus, the plan card and its form, writing and changing progress,
  the document card with versions, the view beside the conversation for pages, sheets and slides,
  the Documents tab, the Restricted question) and a document variant of Allow once with the cost
  range and this month's spend. The window polls `GET /documents/{id}/progress` while a part is
  written, as it polls an answer.
- Electron main (`apps/desktop/src/main/ipc/documents.ts`) shows the system save window (Word,
  PDF, Excel types), reads the write and change streams to their end with no time limit, and makes
  the PDF by printing the window's own HTML in a hidden window with scripts off and every request
  refused, A4 with the page number at the foot. Show in folder opens only copies saved in this
  session. The window never passes a path.
- A deleted document keeps one line where its card was (`document_deleted`, R13), and a document
  stores who it is for (`audience`, migration 0033) for the line under the title (D9).
