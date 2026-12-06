# Knowledge library

The owner's reading materials: Markdown documents with sources and tags, organised under `##`
sections, linked to the tickets and skills they serve (ADR 0012).

## Who uses it

The owner saves, reads and organises materials. ChatGPT saves research to the library and updates a
material's content, but never deletes or reorganises.

## Entry points

- Screens: `/knowledge` (search and filter), `/knowledge/new`, `/knowledge/:id` (read and edit);
  the Research section of a ticket's detail page, with a reading panel and its ancestors' materials;
  a skill's reading list ([learning-maps.md](learning-maps.md)).
- API: `/api/v1/materials` (with `POST /materials/bulk-delete` for up to 100),
  `/api/v1/tickets/{id}/materials`.
- ChatGPT: `search_materials`, `get_material`, `save_material`, `update_material`
  ([chatgpt-connector.md](chatgpt-connector.md)).

## Rules and limits

- **Sources** are http(s) URLs only.
- **Filters:** text, tag and read state, and by project (`ticket_id`: that ticket and its
  subtasks), learning goal or skill.
- **Read state is derived** from `read_at`: unread, read, or updated since read.
- **Linking.** A material linked to a ticket is inherited by its subtasks. A
  `[text](material:<id>#<section>)` reference in a ticket description links it on save. Section
  slugs follow one rule, kept in both `backend/.../knowledge/sections.py` and
  `frontend/src/knowledge/sections.ts`.
- **Mermaid** code blocks render lazily as images; images themselves are not stored.
- **ChatGPT never overwrites the owner's edit:** its update carries the version it last read
  (`expected_updated_at`) and is refused with `409` if the material changed since.
- **Lifetime.** A material created for a ticket (the first of its `ticket_ids`) or by a goal's map
  is deleted with that ticket or goal, unless it is used elsewhere.
- Deleting, marking read and linking or unlinking by hand are browser only.
