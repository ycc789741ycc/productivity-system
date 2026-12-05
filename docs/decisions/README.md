# Decision records

Decisions that are costly to reverse or non-obvious to the next reader. An
accepted record is immutable apart from its status line: a changed mind is a
new record that supersedes the old one.

| # | Decision | Status |
|---|---|---|
| [0001](0001-keep-each-machines-shape-in-its-own-deploy-folder.md) | Each machine's shape lives in its own folder in deploy/, named by .machine | Accepted |
| [0002](0002-release-a-version-tag-built-on-the-machine.md) | A release is a version tag on master, built and rolled out on the machine that runs it | Accepted |
| [0003](0003-allow-scoped-personal-api-tokens.md) | Programs authenticate with scoped personal API tokens that each route opts into | Accepted |
| [0004](0004-reach-chatgpt-through-openai-secure-mcp-tunnel.md) | ChatGPT reaches a flashcard-only MCP server through OpenAI's Secure MCP Tunnel | Accepted |
| [0005](0005-remove-news-and-keep-the-ai-settings-names.md) | The news module is removed; its AI plumbing moves to ai/ under the old news_ai_* names | Accepted |
| [0006](0006-measure-progress-in-tickets-and-estimated-hours.md) | Progress is measured in tickets and fixed-size hour estimates, counted on leaf tickets in their due period | Accepted |
| [0007](0007-chatgpt-manages-tickets-through-the-mcp-server.md) | ChatGPT reads and edits tickets through the same MCP server, and can never delete one | Accepted |
| [0008](0008-plan-weekly-sprints-from-a-ranked-backlog.md) | Work is planned in sprints pulled from one ranked backlog, sized by sprint history; ChatGPT only proposes plans | Accepted |
| [0009](0009-chatgpt-plans-learning-maps-and-grades-by-rubric.md) | ChatGPT plans learning maps and may grade open answers by rubric ticks; the user accepts, takes every test and has the last word on scores | Accepted |
| [0010](0010-keep-ticket-comments-in-the-app-and-send-lineage-with-the-ticket.md) | Ticket comments are plain-text notes kept in the app; a ticket's detail carries its whole ancestor chain | Accepted |
| [0011](0011-render-user-text-as-markdown-in-the-browser.md) | Ticket descriptions, comments and flashcards are stored as Markdown source and rendered safely in the browser (replaces 0010's plain-text comment display) | Accepted |
| [0012](0012-keep-reading-materials-linked-to-tickets-and-skills.md) | Reading materials live in one library, linked to tickets and learning skills; ChatGPT saves them directly and test questions cite them (amends 0011: `material:` links and Mermaid) | Accepted |
| [0013](0013-chatgpt-learning-maps-are-active-at-once.md) | ChatGPT's learning maps are active at once, with no Draft to accept; a map can be replaced until the user starts it (amends 0009) | Accepted |
| [0014](0014-run-production-postgres-on-the-mac-with-an-off-site-copy.md) | Production's Postgres runs on the Mac beside the app; Neon keeps an hourly off-site copy (replaces 0001's hosted production database) | Accepted |
| [0015](0015-gate-every-change-in-ci-and-scan-what-ships.md) | CI gates every change through the make targets on a `ci` machine; the scan blocks only a version tag or a change to what it reads, and a daily scan owns new advisories (adds a machine to 0001) | Accepted |
| [0016](0016-run-tests-and-gates-in-containers-and-keep-schema-rollback-local.md) | Tests and gates run in containers from a `test` image stage; migrations roll back only on `local`; the make targets take the guideline's names (replaces 0001's host tests, 0002/0014's production `make rollback`, 0015's host toolchain) | Accepted |
