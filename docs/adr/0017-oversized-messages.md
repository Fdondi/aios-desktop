# ADR 0017 — A message too big for the model is refused, not cut

**Status:** proposed · **Date:** 2026-11-30

**Context.** The context builder (G-04, MVP 11.2) rebuilds each request from the database: the
latest summary, then the newest messages that fit the model's budget. The budget is the context
the engine is started with (at most 16,384 tokens), minus 1,500 tokens kept for the answer and
the AIOS system prompt. The specification does not say what happens in two cases: a single new
message bigger than the whole budget, and a summary that would not fit.

**Decision.**
- **A message bigger than the budget is refused.** `POST /conversations/{id}/messages` answers
  `413 message_too_large`, nothing is sent to the model, and a `refusal` event records the token
  count and the budget (numbers only, no content). The text stays in the message box, so the
  person can shorten it or send it in parts. It is never cut silently: an answer to half a
  question looks like an answer to the whole one.
- **Tokens are counted the way the model counts them:** the engine's own tokenizer when the model
  is loaded, otherwise characters ÷ 3.5 with a 20 % margin, so the estimate errs on the side of
  refusing.
- **Only Local conversations are checked.** Company and linked resources have their own, larger
  limits and answer with their own error.
- **A summary always fits.** It is capped when it is made (400 tokens, cut at the last full
  sentence; G-05), and the newest message is always kept, so summary, newest messages and the
  answer's reserve stay within the model's context.

**Consequences.**
- A very long paste fails at once with a clear reason, instead of a confused answer.
- Long documents go through My secure knowledge, which sends only the parts that matter.
- The limit depends on the model; a model with a larger context accepts longer messages.

**Where.** `services/backend/aios_backend/apps/chat/service.py` (`context_budget`,
`_check_size`, `SUMMARY_MAX_TOKENS`); tests in `test_chat.py`, `test_g04_tokens.py`,
`test_g05_background_summaries.py`.
