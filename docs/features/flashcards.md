# Flashcards

Question-and-answer cards reviewed on a spaced-repetition schedule, with optional AI-written answers
(ADRs 0004, 0005).

## Who uses it

The owner writes and reviews cards. ChatGPT can save cards it writes in conversation.

## Entry points

- Screens: `/flashcards` (list and quick add), `/flashcards/review`, `/flashcards/stats`.
- API: `/api/v1/flashcards` (including `/batch`, `/due`, `/tags`, `/stats`, `/generate-answer`).
- ChatGPT: `list_flashcard_tags`, `create_flashcards` ([chatgpt-connector.md](chatgpt-connector.md)).

## Rules and limits

- **Schedule:** a doubling ladder. After the Nth successful review in a row the card comes back in
  2^(N-1) days (1, 2, 4, 8, …). "Forgot" resets the ladder and shows the card again 10 minutes later.
- After its last step (5 by default) a card is archived and leaves the review queue.
- **AI answers** use the provider, model and key set in Settings
  ([settings-and-api-tokens.md](settings-and-api-tokens.md)); with AI switched off, answers are
  written by hand.
- **Batches** from ChatGPT hold 1–50 cards and are saved all or none; a retried request with the
  same idempotency key returns the cards the first one created.
- Cards are Markdown, rendered in the browser (ADR 0011).
