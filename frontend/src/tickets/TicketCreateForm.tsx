import { useState } from "react";

import { fromDateInputValue } from "./dateUtils";
import { EstimatePicker } from "./EstimatePicker";
import { useCreateTicket, useTicketList } from "./queries";
import { TICKET_PRIORITIES, type TicketPriority } from "./types";

interface Props {
  onCreated?: (id: string) => void;
  /** Optional: pre-fill the parent picker (e.g. when adding a child from a
   * detail page). The user can still change it before submitting. */
  defaultParentId?: string;
  /** Optional: render a more compact heading + Cancel button when used
   * inline (child-of-parent flow). */
  variant?: "page" | "inline";
  onCancel?: () => void;
}

function todayInputValue(): string {
  return new Date().toISOString().slice(0, 10);
}

function plusDaysInputValue(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

export function TicketCreateForm({
  onCreated,
  defaultParentId,
  variant = "page",
  onCancel,
}: Props) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState<TicketPriority>("Medium");
  const [parentId, setParentId] = useState<string>(defaultParentId ?? "");
  // Sensible defaults so the user doesn't have to fill these every time:
  // start today, due in one week.
  const [startAt, setStartAt] = useState<string>(todayInputValue);
  const [dueAt, setDueAt] = useState<string>(() => plusDaysInputValue(7));
  const [estimate, setEstimate] = useState<number | null>(null);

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
        estimate_minutes: estimate,
      },
      {
        onSuccess: (ticket) => {
          setTitle("");
          setDescription("");
          setPriority("Medium");
          setParentId(defaultParentId ?? "");
          setStartAt(todayInputValue());
          setDueAt(plusDaysInputValue(7));
          setEstimate(null);
          onCreated?.(ticket.id);
        },
      },
    );
  };

  const heading = variant === "inline" && defaultParentId ? "New child ticket" : "New ticket";

  return (
    <form className="card ticket-create" onSubmit={onSubmit} aria-label={heading}>
      <h2>{heading}</h2>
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
      <EstimatePicker value={estimate} onChange={setEstimate} disabled={create.isPending} />
      {create.error ? (
        <p role="alert" className="error">
          {create.error.detail ?? "Could not create ticket."}
        </p>
      ) : null}
      <div className="row">
        <button type="submit" disabled={create.isPending || !title.trim()}>
          {create.isPending ? "Creating…" : "Create"}
        </button>
        {onCancel ? (
          <button
            type="button"
            className="secondary"
            onClick={onCancel}
            disabled={create.isPending}
          >
            Cancel
          </button>
        ) : null}
      </div>
    </form>
  );
}
