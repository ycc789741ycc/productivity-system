import { useId, useState } from "react";

import { Markdown } from "./Markdown";

interface Props {
  label: string;
  value: string;
  onChange: (value: string) => void;
  maxLength?: number;
  rows?: number;
  placeholder?: string;
  required?: boolean;
  className?: string;
  /** Called on ⌘/Ctrl+Enter, so a form can submit from a multi-line field. */
  onSubmitShortcut?: () => void;
}

type Mode = "write" | "preview";

/** A Markdown textarea with a Write / Preview toggle. */
export function MarkdownField({
  label,
  value,
  onChange,
  maxLength,
  rows = 3,
  placeholder,
  required,
  className,
  onSubmitShortcut,
}: Props) {
  const id = useId();
  const [mode, setMode] = useState<Mode>("write");

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (onSubmitShortcut && e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
      e.preventDefault();
      onSubmitShortcut();
    }
  };

  return (
    <div className={className ? `markdown-field ${className}` : "markdown-field"}>
      <div className="markdown-field-head">
        <label htmlFor={id}>
          <span>{label}</span>
        </label>
        <div className="markdown-field-modes" role="group" aria-label={`${label} view`}>
          <button
            type="button"
            className={mode === "write" ? "is-active" : undefined}
            aria-pressed={mode === "write"}
            onClick={() => setMode("write")}
          >
            Write
          </button>
          <button
            type="button"
            className={mode === "preview" ? "is-active" : undefined}
            aria-pressed={mode === "preview"}
            onClick={() => setMode("preview")}
          >
            Preview
          </button>
        </div>
      </div>
      {mode === "write" ? (
        <textarea
          id={id}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          maxLength={maxLength}
          rows={rows}
          placeholder={placeholder}
          required={required}
        />
      ) : (
        <div className="markdown-field-preview" aria-label={`${label} preview`} role="region">
          {value.trim() ? <Markdown source={value} /> : <p className="muted">Nothing to preview</p>}
        </div>
      )}
      <span className="markdown-field-hint">Markdown supported</span>
    </div>
  );
}
