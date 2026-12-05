import { useState } from "react";

import { MaterialPicker } from "../knowledge";
import { MarkdownField } from "../markdown";
import { fromDateInputValue, toDateInputValue } from "./dateUtils";
import { EstimatePicker } from "./EstimatePicker";
import { useTicketList, useUpdateTicket } from "./queries";
import {
  TICKET_PRIORITIES,
  type Ticket,
  type TicketPriority,
  type TicketUpdateInput,
} from "./types";

interface Props {
  ticket: Ticket;
  onDone?: () => void;
}

export function TicketEditForm({ ticket, onDone }: Props) {
  const [title, setTitle] = useState(ticket.title);
  const [description, setDescription] = useState(ticket.description ?? "");
  const [priority, setPriority] = useState<TicketPriority>(ticket.priority);
  const [parentId, setParentId] = useState<string>(ticket.parent_id ?? "");
  const [startAt, setStartAt] = useState<string>(toDateInputValue(ticket.start_at));
  const [dueAt, setDueAt] = useState<string>(toDateInputValue(ticket.due_at));
  const [estimate, setEstimate] = useState<number | null>(ticket.estimate_minutes);

  const update = useUpdateTicket(ticket.id);
  const candidates = useTicketList({ limit: 100 });
  // Excluding self prevents the most obvious cycle. Deeper cycles still get
  // rejected by the backend with a 422.
  const parentOptions = candidates.data?.items.filter((t) => t.id !== ticket.id) ?? [];

  const cleanedDescription = description.trim() === "" ? null : description.trim();
  const newStart = fromDateInputValue(startAt);
  const newDue = fromDateInputValue(dueAt);

  const dirty =
    title.trim() !== ticket.title ||
    cleanedDescription !== ticket.description ||
    priority !== ticket.priority ||
    (parentId || null) !== ticket.parent_id ||
    estimate !== ticket.estimate_minutes ||
    (newStart ?? ticket.start_at).slice(0, 10) !== ticket.start_at.slice(0, 10) ||
    (newDue ?? null) !== (ticket.due_at ? ticket.due_at.slice(0, 10) + "T00:00:00Z" : null);

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!dirty || !title.trim()) return;

    const patch: TicketUpdateInput = {
      title: title.trim(),
      description: cleanedDescription,
      priority,
      parent_id: parentId === "" ? null : parentId,
      due_at: newDue,
      estimate_minutes: estimate,
    };
    if (newStart) patch.start_at = newStart;

    update.mutate(patch, { onSuccess: () => onDone?.() });
  };

  return (
    <form className="card ticket-edit" onSubmit={onSubmit} aria-label="Edit ticket">
      <h2>Edit ticket</h2>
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
      <MarkdownField
        label="Description"
        value={description}
        onChange={setDescription}
        maxLength={10000}
        rows={4}
      />
      <MaterialPicker
        onPick={(link) =>
          setDescription((d) => (d.trim() ? `${d}${/\s$/.test(d) ? "" : " "}${link}` : link))
        }
      />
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
        <span>Parent ticket</span>
        <select value={parentId} onChange={(e) => setParentId(e.target.value)}>
          <option value="">None — top-level ticket</option>
          {parentOptions.map((t) => (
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
          <span>Due date</span>
          <input type="date" value={dueAt} onChange={(e) => setDueAt(e.target.value)} />
        </label>
      </div>
      <EstimatePicker value={estimate} onChange={setEstimate} disabled={update.isPending} />
      {update.error ? (
        <p role="alert" className="error">
          {update.error.detail ?? "Could not save changes."}
        </p>
      ) : null}
      <div className="row">
        <button type="submit" disabled={update.isPending || !dirty || !title.trim()}>
          {update.isPending ? "Saving…" : "Save"}
        </button>
        {onDone ? (
          <button type="button" className="secondary" onClick={onDone}>
            Cancel
          </button>
        ) : null}
      </div>
    </form>
  );
}
