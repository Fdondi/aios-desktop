"""Files from text (Documents as output v1.0, D1, B3, B4, B6, B13): one reader turns the Markdown
an answer or a document is kept as into blocks, and fixed code builds a Word, Excel or PowerPoint
file from them. Nothing here runs anything a model wrote (R1), opens a connection (R2) or writes
to a folder (R6): every builder returns bytes. Shared by the chat and documents apps, which may
not import each other."""
