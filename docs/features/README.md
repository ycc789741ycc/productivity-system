# Features

What the system does, one document per feature, described from the outside: who uses it, where it
is reached, and its rules and limits. The API's request and response shapes are not repeated here:
they are in the OpenAPI document the backend serves at `/api/v1/docs`.

| Document | Summary |
|---|---|
| [accounts-and-sign-in.md](accounts-and-sign-in.md) | Open registration, sessions, the bootstrap account, and per-user isolation |
| [tickets.md](tickets.md) | Ticket fields, the status lifecycle, hierarchy, comments, archive and delete |
| [board-and-timeline.md](board-and-timeline.md) | The active sprint's Kanban board and the Gantt timeline |
| [sprints-and-backlog.md](sprints-and-backlog.md) | The ranked backlog, sprints, the forecast and ChatGPT's proposals |
| [progress.md](progress.md) | Week, month and sprint reviews in tickets and hours, with due-date slip |
| [learning-maps.md](learning-maps.md) | Skill maps with prerequisites, tests, rubric scoring and reading lists |
| [knowledge-library.md](knowledge-library.md) | Reading materials linked to tickets and skills, with read state |
| [flashcards.md](flashcards.md) | Spaced-repetition cards with optional AI answers |
| [settings-and-api-tokens.md](settings-and-api-tokens.md) | AI provider, capacity and sprint length, and scoped personal API tokens |
| [chatgpt-connector.md](chatgpt-connector.md) | ChatGPT's tools through the MCP server and OpenAI's tunnel: setup, behaviour, threat model |
