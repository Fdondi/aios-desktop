/**
 * Browser preview only: Documents as output with sample text, kept in memory. The desktop app
 * never uses this; there the backend plans, writes and builds every file.
 */
import type { AiosBridge, DocumentContent, DocumentKind, DocumentPlanItem, DocumentProgress, Conversation as LiveConversation, Message as LiveMessage, WrittenDocument } from "@aios/bridge-contract";

interface Deps {
  messages: () => LiveMessage[];
  conversation: (id: string) => LiveConversation;
  reply: (c: LiveConversation, text: string) => LiveMessage;
  newId: () => string;
  record: (event: string, fields: { project_id?: string | null; conversation_id?: string | null; payload?: Record<string, string | number | boolean | null> }) => number;
  fail: (code: string) => never;
  wait: (ms: number) => Promise<unknown>;
  restricted: (conversationId: string) => boolean;
}

const LEFT = {
  library_documents: 2,
  library_read_in_full: true,
  web_pages: 0,
  pictures: 1,
  tables_too_wide: 0,
  figures_as_text: 0,
  figures_as_text_examples: [],
  figures_not_found: [],
  details_hidden: 0,
};

const REPORT: DocumentPlanItem[] = [
  { title: "Summary", note: "What changed this quarter, and what we recommend." },
  { title: "Costs", note: "Q4 spend for each supplier, and Kestrel’s price rise." },
  { title: "Delivery and payment terms", note: "On-time deliveries and payment terms, side by side." },
  { title: "Risks", note: "Northgate’s late deliveries, and how much rests on Kestrel." },
  { title: "Recommendation", note: "What to change from February, and what to keep." },
];
const SLIDES: DocumentPlanItem[] = [
  { title: "Suppliers: where we stand", note: "Title slide." },
  { title: "What we spent in Q4", note: "Spend by supplier." },
  { title: "Who delivered on time", note: "On-time rates." },
  { title: "Payment terms", note: "Days to pay." },
  { title: "Risks", note: "Late deliveries and reliance on Kestrel." },
  { title: "Recommendation", note: "Keep Kestrel, move part of Northgate to Alder." },
];
const TEXT: Record<string, string> = {
  Summary:
    "Kestrel Packaging remains our main supplier and delivered 96% of orders on time. Northgate Cartons fell to 89%, with most of its late deliveries in November. Alder Print & Pack was the most punctual at 98%, but it is the smallest of the three and asks for payment within 30 days.\n\nWe recommend keeping Kestrel as the main supplier and moving part of Northgate’s volume to Alder from February.",
  Costs:
    "Spend in the fourth quarter, from the supplier scorecard:\n\n| Supplier | Q4 spend | Price change in 2026 |\n|---|---|---|\n| Kestrel Packaging | €184,200 | +4% from 1 October |\n| Northgate Cartons | €141,750 | None |\n| Alder Print & Pack | €96,400 | None |\n\nKestrel’s prices rose by 4% on 1 October, as clause 7.2 of the supply contract allows once a year.\n\n![chart](scorecard.png)",
  "Delivery and payment terms":
    "| Supplier | On time | Payment terms |\n|---|---|---|\n| Kestrel Packaging | 96% | 60 days |\n| Northgate Cartons | 89% | 45 days |\n| Alder Print & Pack | 98% | 30 days |\n\nMost of Northgate’s late deliveries were in November, when 9 of 31 deliveries arrived after the agreed day.",
  Risks: "- Northgate’s late deliveries put the January production plan at risk.\n- Kestrel carries more than 40% of our packaging spend.\n- Alder’s 30-day terms would bring payments forward.",
  Recommendation: "Keep Kestrel as the main supplier. From February, move about a third of Northgate’s volume to Alder, and review Northgate again at the end of March.",
};

const docs = new Map<string, WrittenDocument>();
const texts = new Map<string, Array<Array<{ title: string; text: string }>>>();
let live: { id: string; text: string; changed?: NonNullable<DocumentProgress["changing"]> } | null = null;
let stopping = false;

function sectionText(title: string, kind: DocumentKind): string {
  if (kind === "presentation") return `- ${title}: the main point, in a short line\n- A second point\n- A third point\n\nNotes: What to say while this slide is shown.`;
  return TEXT[title] ?? `${title}: written from this conversation.`;
}

export function simDocuments(d: Deps): AiosBridge["documents"] {
  const get = (id: string) => docs.get(id) ?? d.fail("not_found");
  const latest = (id: string) => (texts.get(id) ?? [[]]).at(-1) ?? [];
  const card = (doc: WrittenDocument, content: string, extra: Partial<LiveMessage> = {}): LiveMessage => {
    const c = d.conversation(doc.conversation_id);
    const m = { ...d.reply(c, content), content, document_id: doc.id, document_version: doc.version, ...extra };
    d.messages().push(m);
    return m;
  };
  const writeFrom = async (doc: WrittenDocument, from: number) => {
    stopping = false;
    doc.status = "writing";
    const sections = [...latest(doc.id)];
    for (let i = from; i < doc.plan.length; i++) {
      const full = sectionText(doc.plan[i].title, doc.kind);
      live = { id: doc.id, text: "" };
      for (const word of full.split(" ")) {
        if (stopping) break;
        live.text += (live.text ? " " : "") + word;
        await d.wait(40);
      }
      live = null;
      if (stopping) {
        doc.status = "stopped";
        doc.updated_at = new Date().toISOString();
        return { status: "stopped" as const, error: null, version: doc.version };
      }
      sections.push({ title: doc.plan[i].title, text: full });
      texts.set(doc.id, [...(texts.get(doc.id) ?? []).slice(0, -1), sections]);
      doc.written = sections.length;
      doc.pages = Math.max(1, Math.round(sections.length * 0.9));
      doc.updated_at = new Date().toISOString();
    }
    doc.status = "done";
    doc.sections = sections.length;
    d.record("document_created", { conversation_id: doc.conversation_id, payload: { document_id: doc.id, kind: doc.kind, file_type: doc.file_type, provider: "local", parts: sections.length } });
    return { status: "done" as const, error: null, version: doc.version };
  };

  return {
    list: async (conversationId) => [...docs.values()].filter((x) => x.conversation_id === conversationId),
    forProject: async (projectId) => [...docs.values()].filter((x) => x.project_id === projectId).sort((a, b) => b.updated_at.localeCompare(a.updated_at)),
    get: async (id) => ({ ...get(id) }),
    content: async (id, version) => {
      const doc = get(id);
      const all = texts.get(id) ?? [[]];
      const sections = all[(version ?? all.length) - 1] ?? [];
      const content: DocumentContent = {
        document_id: id,
        number: version ?? doc.version,
        title: doc.title,
        kind: doc.kind,
        language: "en",
        sections,
        sources: [
          { title: "Supplier scorecard Q4 2026.xlsx", place: "sheet Q4", url: null },
          { title: "Kestrel supply contract.pdf", place: "page 12", url: null },
        ],
        left_out: doc.left_out,
        audience: doc.audience,
        created_at: doc.created_at,
        plan: doc.plan,
        status: doc.status,
        sheets:
          doc.file_type === "xlsx"
            ? [
                {
                  name: "Suppliers",
                  chart: false,
                  rows: [
                    ["Supplier", "Q4 spend", "On time", "Payment terms"].map((text) => ({ text, kind: "header" as const })),
                    [{ text: "Kestrel Packaging", kind: "text" as const }, { text: "€184,200", kind: "kept" as const }, { text: "96%", kind: "percent" as const }, { text: "60 days", kind: "text" as const }],
                    [{ text: "Northgate Cartons", kind: "text" as const }, { text: "€141,750", kind: "kept" as const }, { text: "89%", kind: "percent" as const }, { text: "45 days", kind: "text" as const }],
                    [{ text: "Alder Print & Pack", kind: "text" as const }, { text: "€96,400", kind: "kept" as const }, { text: "98%", kind: "percent" as const }, { text: "30 days", kind: "text" as const }],
                  ],
                },
                { name: "Sources", chart: false, rows: [[{ text: "Supplier scorecard Q4 2026.xlsx, sheet Q4", kind: "text" as const }]] },
              ]
            : undefined,
      };
      return content;
    },
    progress: async (id) => {
      const doc = get(id);
      const active = live?.id === id;
      return { document_id: id, status: doc.status, active, phase: active ? "streaming" : doc.status === "writing" ? "preparing" : null, text: active ? (live?.text ?? "") : "", changing: active ? (live?.changed ?? null) : null, section: active ? (live?.changed?.sections[0]?.number ?? null) : null };
    },
    intent: async (conversationId, text) => {
      const mine = [...docs.values()].filter((x) => x.conversation_id === conversationId && x.status !== "plan");
      if (mine.length && /\b(shorten|rewrite|make (section|slide)|change (section|slide)|add a (section|slide)|take out|shorter|longer)\b/i.test(text)) return { action: "change", document_id: mine.at(-1)!.id };
      if (!/\b(write|make|create|draft|turn|put)\b/i.test(text)) return { action: null };
      if (/\b(slides?|presentation|deck|powerpoint)\b/i.test(text)) return { action: "create", kind: "presentation", file_type: "pptx" };
      if (/\b(excel|workbook|spreadsheet)\b/i.test(text)) return { action: "create", kind: "document", file_type: "xlsx" };
      if (/\b(report|document|word|pdf|briefing|letter|minutes|write.?up)\b/i.test(text)) return { action: "create", kind: "document", file_type: /\bpdf\b/i.test(text) ? "pdf" : "docx" };
      return { action: null };
    },
    plan: async (conversationId, input) => {
      const c = d.conversation(conversationId);
      await d.wait(1200);
      const kind = input.kind ?? "document";
      const fileType = input.file_type ?? (kind === "presentation" ? "pptx" : "docx");
      const now = new Date().toISOString();
      const user: LiveMessage = { ...d.reply(c, input.text), id: d.newId(), role: "user", content: input.text, completion_tokens: 0, asked_for: input.asked_for ?? null };
      d.messages().push(user);
      const short = fileType === "xlsx";
      const doc: WrittenDocument = {
        id: d.newId(),
        conversation_id: conversationId,
        conversation_title: c.title,
        message_id: null,
        kind,
        file_type: fileType,
        title: kind === "presentation" ? "Suppliers: where we stand" : short ? "Supplier figures Q4 2026" : "Supplier review Q4 2026",
        status: "plan",
        version: 1,
        sections: short ? 1 : kind === "presentation" ? SLIDES.length : REPORT.length,
        written: 0,
        pages: 0,
        plan: short ? [{ title: "Suppliers", note: "One table." }] : kind === "presentation" ? SLIDES : REPORT,
        left_out: short ? { ...LEFT, pictures: 0, figures_as_text: 3, figures_as_text_examples: ["€184,200", "€141,750", "€96,400"] } : LEFT,
        versions: [{ number: 1, created_at: now, changed: null }],
        created_at: now,
        updated_at: now,
        audience: kind === "presentation" ? null : "the board",
        language: "en",
        provider: "local",
        model_id: c.model_id,
        from_knowledge: true,
        from_document: null,
        plan_details_hidden: 0,
        plan_library_documents: 2,
        workbook: short ? { tables: 1, rows: 3, sheets: 2 } : null,
        project_id: c.project_id,
      };
      docs.set(doc.id, doc);
      texts.set(doc.id, [[]]);
      const m = card(doc, "");
      doc.message_id = m.id;
      return { wanted: true, document_id: doc.id, message_id: m.id, short };
    },
    estimate: async (_conversationId, kind, sections) => {
      const low = kind === "presentation" ? 5 : 3;
      const high = kind === "presentation" ? 20 : 12;
      return sections ? { requests: sections, tokens_in: 4000 * sections, tokens_out: 700 * sections, cost: 0.02 * sections } : { requests: high + 1, tokens_in: 0, tokens_out: 0, cost: null, sections_low: low, sections_high: high, cost_low: 0.08, cost_high: 0.26 };
    },
    updatePlan: async (id, plan) => {
      const doc = get(id);
      doc.plan = plan.items;
      doc.title = plan.title;
      doc.sections = plan.items.length;
    },
    write: async (id) => {
      const doc = get(id);
      return writeFrom(doc, doc.written);
    },
    change: async (id, text) => {
      const doc = get(id);
      const c = d.conversation(doc.conversation_id);
      d.messages().push({ ...d.reply(c, text), id: d.newId(), role: "user", content: text, completion_tokens: 0 });
      const n = Number(/\b(?:section|slide)\s+(\d+)/i.exec(text)?.[1] ?? 2);
      const at = Math.min(Math.max(1, n), doc.plan.length) - 1;
      const before = latest(id);
      const changed = { op: "change" as const, sections: [{ number: at + 1, title: doc.plan[at].title }] };
      live = { id, text: "", changed };
      await d.wait(1500);
      live = null;
      doc.versions.push({ number: doc.version + 1, created_at: new Date().toISOString(), changed });
      const next = before.map((s, i) => (i === at ? { ...s, text: s.text.split("\n\n")[0] } : s));
      texts.set(id, [...(texts.get(id) ?? []), next].slice(-10));
      doc.version += 1;
      doc.updated_at = new Date().toISOString();
      card(doc, "");
      d.record("document_changed", { conversation_id: doc.conversation_id, payload: { document_id: id, version: doc.version, file_type: doc.file_type, kind: doc.kind, op: "change", section: at + 1 } });
      return { status: "done", error: null, version: doc.version };
    },
    stop: async () => {
      stopping = true;
    },
    remove: async (id) => {
      const doc = get(id);
      docs.delete(id);
      const cards = d.messages().filter((m) => m.document_id === id);
      cards.forEach((m, i) => {
        if (i === cards.length - 1) Object.assign(m, { document_id: null, document_deleted: true });
        else d.messages().splice(d.messages().indexOf(m), 1);
      });
      d.record("document_deleted", { conversation_id: doc.conversation_id, payload: { document_id: id, file_type: doc.file_type, versions: doc.versions.length } });
    },
    saveTarget: async (id) => {
      const doc = get(id);
      return { file_name: doc.title, file_types: doc.kind === "presentation" ? ["pptx"] : doc.file_type === "xlsx" ? ["xlsx"] : ["docx", "pdf", "xlsx"], restricted: d.restricted(doc.conversation_id) };
    },
    answerSaveTarget: async (messageId) => {
      const m = d.messages().find((x) => x.id === messageId) ?? d.fail("not_found");
      return { file_name: d.conversation(m.conversation_id).title, file_types: ["docx", "pdf", ...(/\|/.test(m.content) ? (["xlsx"] as const) : [])], restricted: d.restricted(m.conversation_id) };
    },
    // A browser cannot show the system's save window: the preview says where the copy would go.
    saveCopy: async (id, input) => {
      const doc = get(id);
      await d.wait(400);
      return { path: `Documents/${doc.title}.${input.file_type}`, folder: "Documents", file_name: `${doc.title}.${input.file_type}`, size_bytes: 61_000, file_type: input.file_type, left_out: doc.left_out };
    },
    saveAnswer: async (messageId, input) => {
      const m = d.messages().find((x) => x.id === messageId) ?? d.fail("not_found");
      await d.wait(400);
      const name = d.conversation(m.conversation_id).title;
      return { path: `Documents/${name}.${input.file_type}`, folder: "Documents", file_name: `${name}.${input.file_type}`, size_bytes: 24_000, file_type: input.file_type, left_out: { ...LEFT, library_documents: 0, pictures: 0 } };
    },
    showInFolder: async () => undefined,
  };
}
