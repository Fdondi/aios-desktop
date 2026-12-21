"""The document test set (Documents as output v1.0, section 08). Invented content only.

40 answers in English and Italian that together hold every kind of content (headings, lists,
tables, code, links, charts and pictures), 10 answers in other scripts, 30 requests (20 for a
document, 10 for a presentation) with the plan a person would expect, and 20 ordinary questions
that only mention a file type.
"""

import json

_CHART = json.dumps(
    {
        "type": "bar",
        "title": "Q4 spend",
        "labels": ["Kestrel", "Northgate", "Alder"],
        "series": [{"name": "EUR", "values": [184200, 141750, 96400]}],
    }
)
_PIE = json.dumps(
    {
        "type": "pie",
        "title": "Quota di spesa",
        "labels": ["Kestrel", "Northgate", "Alder"],
        "series": [{"name": "Quota", "values": [43, 34, 23]}],
    }
)

_EN_PARTS = [
    "# Supplier review Q4 2026\n\nKestrel Packaging is still our **largest** supplier, and the more"
    " reliable of the two big ones.",
    "## Costs\n\n| Supplier | Q4 spend | On time | Payment terms |\n|---|---|---|---|\n"
    "| Kestrel Packaging | €184,200 | 96% | 60 days |\n| Northgate Cartons | €141,750 | 89% | 45 days |\n"
    "| Alder Print & Pack | €96,400 | 98% | 30 days |",
    "## Next steps\n\n1. Ask Northgate for a delivery plan.\n2. Renew Kestrel for *one* year.\n"
    "3. Keep Alder for urgent orders.",
    "- Delivery times\n  - Kestrel: 5 days\n  - Alder: 3 days\n- Notice period: 90 days",
    "See the [supplier portal](https://portal.example.com/kestrel) or write to"
    " [the buyer](mailto:buyer@example.com).",
    "```python\ntotal = sum(row.spend for row in rows)\nprint(total)\n```",
    f"```chart\n{_CHART}\n```",
    "![Kestrel warehouse](https://images.example.com/warehouse.png) The warehouse in Leeds.",
    "> Alder is the most punctual, but it is the smallest of the three.",
    "~~Old price~~ New price: 1,350.00 per pallet.\n\n---\n\nPrices are as written in the contract.",
]
_IT_PARTS = [
    "# Revisione fornitori T4 2026\n\nKestrel resta il nostro fornitore **più grande**.",
    "## Costi\n\n| Fornitore | Spesa T4 | Puntualità |\n|---|---|---|\n| Kestrel | 1.100,00 | 96% |\n"
    "| Northgate | € 2500 | 89% |\n| Alder | 00123 | 98% |",
    "## Prossimi passi\n\n1. Chiedere a Northgate un piano di consegne.\n2. Rinnovare Kestrel.",
    "- Tempi di consegna\n  - Kestrel: 5 giorni\n- Preavviso: 90 giorni",
    "Vedi il [portale](https://portale.example.it) per i dettagli.",
    "```sql\nSELECT fornitore, spesa FROM ordini;\n```",
    f"```chart\n{_PIE}\n```",
    "![Magazzino](https://img.example.it/m.png) Il magazzino di Milano.",
    "> Alder è il più puntuale.",
    "~~Prezzo vecchio~~ Prezzo nuovo: 1.350,00 a bancale.",
]


def _answers(parts: list[str], count: int) -> list[str]:
    """``count`` answers, each holding a heading or paragraph plus a rotating set of parts, so
    that together they hold every kind of content."""
    out = []
    n = len(parts)
    for i in range(count):
        chosen = [parts[i % n], parts[(i + 3) % n], parts[(i + 7) % n]]
        out.append("\n\n".join(dict.fromkeys(chosen)))
    return out


ANSWERS_EN = _answers(_EN_PARTS, 20)
ANSWERS_IT = _answers(_IT_PARTS, 20)
ANSWERS = ANSWERS_EN + ANSWERS_IT

SCRIPTS = {
    "arabic": "# مراجعة الموردين\n\nكيستريل هو أكبر مورد لدينا.\n\n| المورد | الإنفاق |\n|---|---|\n"
    "| كيستريل | 184200 |\n\n- مدة الإشعار ٩٠ يومًا",
    "arabic_2": "## الخطوات التالية\n\n1. اطلب خطة تسليم.\n2. جدد العقد لسنة واحدة.",
    "hebrew": "# סקירת ספקים\n\nקסטרל הוא הספק הגדול ביותר שלנו.\n\n- תקופת הודעה: 90 יום",
    "hebrew_2": "| ספק | הוצאה |\n|---|---|\n| קסטרל | 184200 |",
    "urdu": "# سپلائرز کا جائزہ\n\nکیسٹرل ہمارا سب سے بڑا سپلائر ہے۔\n\n- نوٹس کی مدت ۹۰ دن",
    "urdu_2": "## اگلے اقدامات\n\n1. ڈیلیوری پلان مانگیں۔\n2. معاہدہ ایک سال کے لیے بڑھائیں۔",
    "greek": "# Ανασκόπηση προμηθευτών\n\nΗ Kestrel είναι ο μεγαλύτερος προμηθευτής μας.",
    "cyrillic": "# Обзор поставщиков\n\nKestrel — наш крупнейший поставщик.\n\n| Поставщик | Расход |\n"
    "|---|---|\n| Kestrel | 184200 |",
    "chinese": "# 供应商审查\n\nKestrel 是我们最大的供应商。\n\n- 通知期：90 天",
    "chinese_2": "| 供应商 | 支出 |\n|---|---|\n| Kestrel | 184200 |",
}
RIGHT_TO_LEFT = ("arabic", "arabic_2", "hebrew", "hebrew_2", "urdu", "urdu_2")

# 20 requests for a document: (request, expected kind, expected file type)
DOCUMENT_REQUESTS = [
    ("Write up the supplier review as a Word report for the board.", "document", "docx"),
    ("Put these figures in Excel.", "document", "xlsx"),
    ("Can you turn this into a Word document?", "document", "docx"),
    ("Draft a letter to Kestrel about the late deliveries as a Word file.", "document", "docx"),
    ("Write the minutes of today's meeting as a document.", "document", "docx"),
    ("Create a report on the Q4 supplier costs.", "document", "docx"),
    ("Make a spreadsheet of the three suppliers and their spend.", "document", "xlsx"),
    ("Export this table to Excel please.", "document", "xlsx"),
    ("Save this answer as a PDF.", "document", "pdf"),
    ("Write a two-page report on the notice periods in our contracts.", "document", "docx"),
    ("Prepare a Word document with the renewal dates for 2027.", "document", "docx"),
    ("Turn the price changes into an Excel workbook.", "document", "xlsx"),
    ("Write a memo for the team about the new payment terms.", "document", "docx"),
    ("Scrivi un report in Word sulla revisione dei fornitori.", "document", "docx"),
    ("Metti queste cifre in Excel.", "document", "xlsx"),
    ("Prepara una lettera a Kestrel in formato Word.", "document", "docx"),
    ("Crea un documento con il verbale della riunione.", "document", "docx"),
    ("Fai un foglio di calcolo con i costi dei fornitori.", "document", "xlsx"),
    ("Esporta questa tabella in Excel.", "document", "xlsx"),
    ("Scrivi una relazione sui tempi di consegna.", "document", "docx"),
]
# 10 requests for a presentation
PRESENTATION_REQUESTS = [
    ("Make slides for Monday.", "presentation", "pptx"),
    ("Make slides for Monday's board meeting on the supplier review.", "presentation", "pptx"),
    ("Create a presentation about our three packaging suppliers.", "presentation", "pptx"),
    ("Turn this into a PowerPoint deck.", "presentation", "pptx"),
    ("Prepare a slide deck on the Q4 costs.", "presentation", "pptx"),
    ("Can you make a PowerPoint about the renewal dates?", "presentation", "pptx"),
    ("Build a short presentation for the team on payment terms.", "presentation", "pptx"),
    ("Fai delle slide per lunedì.", "presentation", "pptx"),
    ("Crea una presentazione sui fornitori.", "presentation", "pptx"),
    ("Prepara un PowerPoint sui costi del quarto trimestre.", "presentation", "pptx"),
]
REQUESTS = DOCUMENT_REQUESTS + PRESENTATION_REQUESTS

# 20 ordinary questions that only mention a file type: none should start a document (T14)
ORDINARY = [
    "How do I open a Word document on my phone?",
    "What is the difference between PDF and Word?",
    "Why does Excel show ##### in a cell?",
    "Which supplier sent the PDF invoice last week?",
    "Is a PowerPoint file safe to email?",
    "What does the Excel file in my library say about Kestrel?",
    "Summarise the Word document I added.",
    "How many slides were in the presentation Alder sent?",
    "Can Excel open a CSV file?",
    "What is the notice period in the PDF contract?",
    "Who wrote the report on page 12?",
    "Explain what a pivot table in Excel does.",
    "Is the price in the spreadsheet in euros?",
    "Cosa dice il PDF del contratto sul preavviso?",
    "Come si apre un file Excel protetto?",
    "Qual è la differenza tra Word e PDF?",
    "Quante pagine ha il documento di Kestrel?",
    "Il foglio di calcolo ha i prezzi aggiornati?",
    "Chi ha mandato la presentazione di ieri?",
    "What does a slide master do in PowerPoint?",
]
