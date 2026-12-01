import { useState, type KeyboardEvent } from "react";

import { Icon } from "../Icon";
import { Markdown } from "../markdown";
import { RowMenu } from "../RowMenu";
import { getActivityItems, isEdited, type ActivityFilter } from "./activity";
import { describeTicketEvent } from "./history";
import {
  useCreateTicketComment,
  useDeleteTicketComment,
  useTicketComments,
  useTicketEvents,
  useUpdateTicketComment,
} from "./queries";
import type { Ticket, TicketComment } from "./types";

const FILTERS: { value: ActivityFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "comments", label: "Comments" },
  { value: "history", label: "History" },
];

// Matches the server's limit (TicketCommentCreate).
const COMMENT_MAX_LENGTH = 10_000;

function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** ⌘/Ctrl+Enter submits a comment box. */
function isSubmitShortcut(e: KeyboardEvent<HTMLTextAreaElement>): boolean {
  return e.key === "Enter" && (e.metaKey || e.ctrlKey);
}

interface Props {
  ticket: Ticket;
  /** Ticket id → title, to name parents in history lines. */
  titles: ReadonlyMap<string, string>;
}

/** Comments and history in one stream, newest first, with a box on top to
 * add a comment. */
export function TicketActivity({ ticket, titles }: Props) {
  const comments = useTicketComments(ticket.id);
  const events = useTicketEvents(ticket.id);
  const [filter, setFilter] = useState<ActivityFilter>("all");

  const items = getActivityItems(comments.data?.items ?? [], events.data?.items ?? [], filter);
  const eventList = events.data?.items ?? [];
  // Tickets created before history existed have no "created" event; show
  // the creation time instead.
  const showCreatedFallback =
    filter !== "comments" &&
    events.data !== undefined &&
    !eventList.some((e) => e.kind === "created");
  const loadError = comments.error ?? events.error;

  return (
    <section className="ticket-detail-section" aria-labelledby="activity-heading">
      <div className="activity-head">
        <h2 id="activity-heading" className="section-label">
          Activity
        </h2>
        <div className="segmented" role="group" aria-label="Show">
          {FILTERS.map((f) => (
            <button
              key={f.value}
              type="button"
              aria-pressed={filter === f.value}
              onClick={() => setFilter(f.value)}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      <CommentComposer ticketId={ticket.id} />

      {loadError ? (
        <p role="alert" className="error">
          {loadError.detail ?? "Could not load activity."}
        </p>
      ) : null}

      <ol className="activity">
        {items.map((item) =>
          item.kind === "comment" ? (
            <CommentItem key={item.id} ticketId={ticket.id} comment={item.comment} />
          ) : (
            <li key={item.id} className="activity-event">
              {describeTicketEvent(item.event, titles)}
              <time dateTime={item.at}> · {formatDateTime(item.at)}</time>
            </li>
          ),
        )}
        {showCreatedFallback ? (
          <li className="activity-event">
            Created
            <time dateTime={ticket.created_at}> · {formatDateTime(ticket.created_at)}</time>
          </li>
        ) : null}
        {filter === "comments" && comments.data && comments.data.items.length === 0 ? (
          <li className="activity-event">No comments yet.</li>
        ) : null}
      </ol>
    </section>
  );
}

function CommentComposer({ ticketId }: { ticketId: string }) {
  const create = useCreateTicketComment(ticketId);
  const [body, setBody] = useState("");
  const isBlank = body.trim() === "";

  const submit = () => {
    if (isBlank || create.isPending) return;
    create.mutate(body, { onSuccess: () => setBody("") });
  };

  return (
    <form
      className="comment-composer"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <label htmlFor="comment-body" className="visually-hidden">
        Comment
      </label>
      <textarea
        id="comment-body"
        rows={3}
        placeholder="Write a comment…"
        value={body}
        maxLength={COMMENT_MAX_LENGTH}
        onChange={(e) => setBody(e.target.value)}
        onKeyDown={(e) => {
          if (isSubmitShortcut(e)) {
            e.preventDefault();
            submit();
          }
        }}
      />
      <div className="comment-composer-actions">
        {create.error ? (
          <p role="alert" className="error">
            {create.error.detail ?? "Could not post the comment."}
          </p>
        ) : null}
        <span className="muted comment-hint">⌘/Ctrl + Enter</span>
        <button type="submit" disabled={isBlank || create.isPending}>
          {create.isPending ? "Posting…" : "Comment"}
        </button>
      </div>
    </form>
  );
}

function CommentItem({ ticketId, comment }: { ticketId: string; comment: TicketComment }) {
  const update = useUpdateTicketComment(ticketId);
  const remove = useDeleteTicketComment(ticketId);
  const [draft, setDraft] = useState<string | null>(null);
  const [isConfirmingDelete, setIsConfirmingDelete] = useState(false);
  const isEditing = draft !== null;

  const save = () => {
    if (draft === null || draft.trim() === "" || update.isPending) return;
    update.mutate(
      { ticketCommentId: comment.id, body: draft },
      { onSuccess: () => setDraft(null) },
    );
  };

  return (
    <li className="activity-comment">
      <div className="activity-comment-head">
        <span className="activity-comment-icon" aria-hidden="true">
          <Icon name="comment" size={14} />
        </span>
        <time dateTime={comment.created_at}>{formatDateTime(comment.created_at)}</time>
        {isEdited(comment) ? (
          <span className="muted" title={`Edited ${formatDateTime(comment.updated_at)}`}>
            · edited
          </span>
        ) : null}
        {!isEditing && !isConfirmingDelete ? (
          <RowMenu
            label="Comment actions"
            items={[
              { label: "Edit", onSelect: () => setDraft(comment.body) },
              { label: "Delete", isDanger: true, onSelect: () => setIsConfirmingDelete(true) },
            ]}
          />
        ) : null}
      </div>

      {isEditing ? (
        <form
          className="comment-composer"
          onSubmit={(e) => {
            e.preventDefault();
            save();
          }}
        >
          <label htmlFor={`comment-edit-${comment.id}`} className="visually-hidden">
            Edit comment
          </label>
          <textarea
            id={`comment-edit-${comment.id}`}
            rows={3}
            value={draft}
            maxLength={COMMENT_MAX_LENGTH}
            autoFocus
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (isSubmitShortcut(e)) {
                e.preventDefault();
                save();
              } else if (e.key === "Escape") {
                setDraft(null);
              }
            }}
          />
          <div className="comment-composer-actions">
            {update.error ? (
              <p role="alert" className="error">
                {update.error.detail ?? "Could not save the comment."}
              </p>
            ) : null}
            <button type="button" className="secondary" onClick={() => setDraft(null)}>
              Cancel
            </button>
            <button type="submit" disabled={draft.trim() === "" || update.isPending}>
              {update.isPending ? "Saving…" : "Save"}
            </button>
          </div>
        </form>
      ) : (
        <Markdown source={comment.body} className="activity-comment-body" />
      )}

      {isConfirmingDelete ? (
        <div className="comment-composer-actions">
          {remove.error ? (
            <p role="alert" className="error">
              {remove.error.detail ?? "Could not delete the comment."}
            </p>
          ) : null}
          <button
            type="button"
            className="secondary"
            onClick={() => setIsConfirmingDelete(false)}
            disabled={remove.isPending}
          >
            Cancel
          </button>
          <button
            type="button"
            className="danger-solid"
            onClick={() => remove.mutate(comment.id)}
            disabled={remove.isPending}
          >
            {remove.isPending ? "Deleting…" : "Delete comment"}
          </button>
        </div>
      ) : null}
    </li>
  );
}
