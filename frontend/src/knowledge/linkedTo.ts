interface TicketNode {
  id: string;
  title: string;
  parent_id: string | null;
}

export interface TicketOption {
  id: string;
  label: string;
  depth: number;
}

/**
 * Tickets as an indented tree, roots first, for picking a project. A ticket
 * whose parent isn't in the list is shown as a root.
 */
export function getTicketOptions(tickets: TicketNode[]): TicketOption[] {
  const ids = new Set(tickets.map((t) => t.id));
  const children = new Map<string | null, TicketNode[]>();
  for (const ticket of tickets) {
    const parent = ticket.parent_id && ids.has(ticket.parent_id) ? ticket.parent_id : null;
    children.set(parent, [...(children.get(parent) ?? []), ticket]);
  }
  const options: TicketOption[] = [];
  const visit = (parent: string | null, depth: number) => {
    const level = [...(children.get(parent) ?? [])].sort((a, b) => a.title.localeCompare(b.title));
    for (const ticket of level) {
      options.push({ id: ticket.id, label: ticket.title, depth });
      visit(ticket.id, depth + 1);
    }
  };
  visit(null, 0);
  return options;
}
