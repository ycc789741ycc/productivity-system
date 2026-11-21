import { useId } from "react";

import { ESTIMATE_MINUTES, formatEstimate, formatEstimateSize } from "./estimate";

interface Props {
  value: number | null;
  onChange: (minutes: number | null) => void;
  disabled?: boolean;
}

/** One-tap estimate: ½ 1 2 4 8 16 hours, or none. */
export function EstimatePicker({ value, onChange, disabled }: Props) {
  const labelId = useId();
  return (
    <div className="estimate-field">
      <span id={labelId}>Estimate (hours)</span>
      <div className="estimate-picker" role="group" aria-labelledby={labelId}>
        {ESTIMATE_MINUTES.map((minutes) => (
          <button
            key={minutes}
            type="button"
            aria-pressed={value === minutes}
            aria-label={formatEstimate(minutes)}
            onClick={() => onChange(value === minutes ? null : minutes)}
            disabled={disabled}
          >
            {formatEstimateSize(minutes)}
          </button>
        ))}
        <button
          type="button"
          className="estimate-none"
          aria-pressed={value === null}
          onClick={() => onChange(null)}
          disabled={disabled}
        >
          None
        </button>
      </div>
      <span className="estimate-hint">
        4 ≈ half a day · 8 ≈ a day · 16 ≈ two days. Bigger? Split it into subtasks.
      </span>
    </div>
  );
}
