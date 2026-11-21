import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { TICKET_STATS_KEY, getPeriod, useTicketStats } from "../progress";
import { formatHours } from "../tickets";
import { useUpdateUserSettings, useUserSettings } from "./queries";

const MIN_HOURS = 1;
const MAX_HOURS = 168;

/** Parses the field: null when empty, NaN when not a whole number in range. */
function parseCapacity(text: string): number | null {
  const trimmed = text.trim();
  if (trimmed === "") return null;
  const n = Number(trimmed);
  return Number.isInteger(n) && n >= MIN_HOURS && n <= MAX_HOURS ? n : Number.NaN;
}

export function CapacitySection() {
  const settings = useUserSettings();
  const update = useUpdateUserSettings();
  const qc = useQueryClient();
  // This week's stats carry the velocity the suggestion is based on.
  const [week] = useState(() => getPeriod("week", 0, new Date()));
  const stats = useTicketStats(week.start, week.end);

  const saved = settings.data?.weekly_capacity_hours ?? null;
  const [draft, setDraft] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const text = draft ?? (saved === null ? "" : String(saved));
  const parsed = parseCapacity(text);
  const isValid = !Number.isNaN(parsed);
  const isDirty = isValid && parsed !== saved;

  const velocity = stats.data?.velocity_hours ?? null;
  const suggestion = velocity === null ? null : Math.max(MIN_HOURS, Math.round(velocity));

  function save(next: number | null) {
    setMessage(null);
    update.mutate(
      { weekly_capacity_hours: next },
      {
        onSuccess: () => {
          setDraft(null);
          setMessage(next === null ? "Capacity cleared." : `Saved: ${next} h a week.`);
          void qc.invalidateQueries({ queryKey: TICKET_STATS_KEY });
        },
      },
    );
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isDirty) save(parsed);
  }

  return (
    <form
      id="capacity"
      className="card settings-section"
      onSubmit={handleSubmit}
      aria-label="Weekly capacity"
    >
      <div className="settings-section-head">
        <div className="settings-section-title">
          <h2>Weekly capacity</h2>
          <p>
            The estimated hours you expect to finish in a normal week. The Progress page compares
            your plan against it. Estimated hours run below clock hours, so start from your history,
            not your working week.
          </p>
        </div>
      </div>
      <div className="settings-section-body">
        <div className="capacity-row">
          <label className="capacity-field">
            <span>Estimated hours per week</span>
            <input
              type="number"
              inputMode="numeric"
              min={MIN_HOURS}
              max={MAX_HOURS}
              step={1}
              value={text}
              placeholder="Not set"
              onChange={(e) => {
                setDraft(e.target.value);
                setMessage(null);
              }}
              aria-invalid={!isValid || undefined}
              disabled={settings.isPending}
            />
          </label>
          <button type="submit" disabled={!isDirty || update.isPending}>
            {update.isPending ? "Saving…" : "Save"}
          </button>
        </div>
        {!isValid ? (
          <p className="error" role="alert">
            Enter a whole number from {MIN_HOURS} to {MAX_HOURS}, or leave it empty.
          </p>
        ) : null}
        {suggestion !== null ? (
          <div className="capacity-suggestion">
            <span>
              <strong>Suggested: {formatHours(suggestion)}.</strong> That’s the median you finished
              over your last six full weeks.
            </span>
            {suggestion !== saved ? (
              <button
                type="button"
                className="secondary"
                onClick={() => save(suggestion)}
                disabled={update.isPending}
              >
                Use {suggestion}
              </button>
            ) : null}
          </div>
        ) : (
          <p className="muted capacity-hint">
            A suggestion appears once three weeks have estimated tickets done.
          </p>
        )}
        {update.error ? (
          <div className="error settings-message" role="alert">
            {update.error.detail ?? update.error.message}
          </div>
        ) : null}
        {message ? (
          <div className="settings-message muted" role="status">
            {message}
          </div>
        ) : null}
      </div>
    </form>
  );
}
