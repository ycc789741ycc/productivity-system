import { useState } from "react";

import { fromDateInputValue } from "./dateUtils";
import { useCreateTicket, useTicketList } from "./queries";
import { TICKET_PRIORITIES, type TicketPriority } from "./types";

interface Props {
  onCreated?: (id: string) => void;
}

export function TicketCreateForm({ onCreated }: Props) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState<TicketPriority>("Medium");
  const [parentId, setParentId] = useState<string>("");
  const [startAt, setStartAt] = useState<string>("");
  const [dueAt, setDueAt] = useState<string>("");

  const create = useCreateTicket();
  // Pull existing tickets for the parent picker. Ownership is server-enforced.
  const candidates = useTicketList({ limit: 100 });

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    create.mutate(
      {
        title: title.trim(),
        description: description.trim() || null,
        priority,
        parent_id: parentId || null,
        start_at: fromDateInputValue(startAt) ?? undefined,
        due_at: fromDateInputValue(dueAt),
      },
      {
        onSuccess: (ticket) => {
          setTitle("");
          setDescription("");
          setPriority("Medium");
          setParentId("");
          setStartAt("");
          setDueAt("");
          onCreated?.(ticket.id);
        },
      },
    );
  };

  return (
    <form className="card ticket-create" onSubmit={onSubmit} aria-label="Create ticket">
      <h2>New ticket</h2>
      <label>
        <span>Title</span>
        <input
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={200}
          required
        />
      </label>
      <label>
        <span>Description</span>
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          maxLength={10000}
          rows={3}
        />
      </label>
      <label>
        <span>Priority</span>
        <select value={priority} onChange={(e) => setPriority(e.target.value as TicketPriority)}>
          {TICKET_PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
      </label>
      <label>
        <span>Parent ticket (optional)</span>
        <select value={parentId} onChange={(e) => setParentId(e.target.value)}>
          <option value="">None — top-level ticket</option>
          {candidates.data?.items.map((t) => (
            <option key={t.id} value={t.id}>
              {t.title}
            </option>
          ))}
        </select>
      </label>
      <div className="row">
        <label style={{ flex: 1 }}>
          <span>Start date</span>
          <input type="date" value={startAt} onChange={(e) => setStartAt(e.target.value)} />
        </label>
        <label style={{ flex: 1 }}>
          <span>Due date (optional)</span>
          <input type="date" value={dueAt} onChange={(e) => setDueAt(e.target.value)} />
        </label>
      </div>
      {create.error ? (
        <p role="alert" className="error">
          {create.error.detail ?? "Could not create ticket."}
        </p>
      ) : null}
      <button type="submit" disabled={create.isPending || !title.trim()}>
        {create.isPending ? "Creating…" : "Create"}
      </button>
    </form>
  );
}
