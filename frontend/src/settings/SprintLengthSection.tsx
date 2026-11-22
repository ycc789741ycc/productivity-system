import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { useUpdateUserSettings, useUserSettings } from "./queries";

const LENGTHS = [1, 2, 3, 4] as const;

/** How long each new sprint lasts (ADR 0008). One week unless changed. */
export function SprintLengthSection() {
  const settings = useUserSettings();
  const update = useUpdateUserSettings();
  const qc = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const saved = settings.data?.sprint_length_weeks ?? 1;

  function save(weeks: number) {
    setMessage(null);
    update.mutate(
      // One week is the default, so store it as "not set".
      { sprint_length_weeks: weeks === 1 ? null : weeks },
      {
        onSuccess: () => {
          setMessage(`New sprints last ${weeks === 1 ? "1 week" : `${weeks} weeks`}.`);
          void qc.invalidateQueries({ queryKey: ["tickets", "sprints"] });
        },
      },
    );
  }

  return (
    <section id="sprints" className="card settings-section" aria-labelledby="sprints-heading">
      <div className="settings-section-head">
        <div className="settings-section-title">
          <h2 id="sprints-heading">Sprint length</h2>
          <p>
            How long each new sprint lasts. Sprints already planned or running keep their length,
            and the forecast scales past sprints to the new length.
          </p>
        </div>
      </div>
      <div className="settings-section-body">
        <div className="segmented" role="group" aria-label="Sprint length">
          {LENGTHS.map((weeks) => (
            <button
              key={weeks}
              type="button"
              aria-pressed={saved === weeks}
              disabled={settings.isPending || update.isPending}
              onClick={() => {
                if (weeks !== saved) save(weeks);
              }}
            >
              {weeks === 1 ? "1 week" : `${weeks} weeks`}
            </button>
          ))}
        </div>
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
    </section>
  );
}
