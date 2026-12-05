import type { Material, MaterialSummary, TicketMaterial } from "../knowledge/types";

export const MATERIAL_ID = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";

export function makeMaterialSummary(overrides: Partial<MaterialSummary> = {}): MaterialSummary {
  return {
    id: MATERIAL_ID,
    title: "Postgres MVCC and vacuum",
    excerpt: "An UPDATE writes a new row version.",
    origin: "ChatGPT",
    tags: ["postgres"],
    sources: [{ url: "https://www.postgresql.org/docs/current/mvcc.html", title: "Postgres docs" }],
    read_state: "unread",
    read_at: null,
    ticket_count: 1,
    skill_count: 0,
    created_at: "2026-12-01T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
    ...overrides,
  };
}

export function makeMaterial(overrides: Partial<Material> = {}): Material {
  return {
    ...makeMaterialSummary(),
    created_for: null,
    body: "## Row versions\nAn UPDATE writes a new version.\n\n## The xmin horizon\nVACUUM waits.",
    body_updated_at: "2026-12-01T09:00:00Z",
    sections: [
      { slug: "row-versions", title: "Row versions" },
      { slug: "the-xmin-horizon", title: "The xmin horizon" },
    ],
    tickets: [{ id: "t1", title: "Slow stats query", status: "Doing", linked_by: "ChatGPT" }],
    skills: [],
    citations: [],
    ...overrides,
  };
}

export function makeTicketMaterial(overrides: Partial<TicketMaterial> = {}): TicketMaterial {
  return {
    id: MATERIAL_ID,
    title: "Postgres MVCC and vacuum",
    origin: "ChatGPT",
    tags: [],
    read_state: "unread",
    linked_from: "ticket",
    ancestor_ticket_id: null,
    ancestor_title: null,
    ...overrides,
  };
}
