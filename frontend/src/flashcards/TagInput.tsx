import { useRef, useState } from "react";

interface Props {
  value: string[];
  onChange: (tags: string[]) => void;
  suggestions?: string[];
  disabled?: boolean;
}

function parseTags(raw: string): string[] {
  return raw
    .split(",")
    .map((t) => t.trim().toLowerCase())
    .filter(Boolean);
}

export function TagInput({ value, onChange, suggestions = [], disabled }: Props) {
  const [inputValue, setInputValue] = useState("");
  const [activeIndex, setActiveIndex] = useState(-1);
  const inputRef = useRef<HTMLInputElement>(null);

  const filtered =
    inputValue.trim().length > 0
      ? suggestions.filter(
          (s) => s.startsWith(inputValue.trim().toLowerCase()) && !value.includes(s),
        )
      : [];

  const addTag = (tag: string) => {
    const t = tag.trim().toLowerCase();
    if (t && !value.includes(t)) {
      onChange([...value, t]);
    }
    setInputValue("");
    setActiveIndex(-1);
  };

  const commit = () => {
    if (!inputValue.trim()) return;
    const newTags = parseTags(inputValue).filter((t) => !value.includes(t));
    if (newTags.length > 0) onChange([...value, ...newTags]);
    setInputValue("");
    setActiveIndex(-1);
  };

  const removeTag = (tag: string) => {
    onChange(value.filter((t) => t !== tag));
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (filtered.length > 0) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setActiveIndex((i) => Math.min(i + 1, filtered.length - 1));
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        setActiveIndex((i) => Math.max(i - 1, -1));
        return;
      }
      if (e.key === "Escape") {
        setActiveIndex(-1);
        setInputValue("");
        return;
      }
      // Indexing with -1 (nothing highlighted) also yields undefined.
      const highlighted = filtered[activeIndex];
      if (e.key === "Enter" && highlighted !== undefined) {
        e.preventDefault();
        addTag(highlighted);
        return;
      }
    }
    if (e.key === "Enter") {
      e.preventDefault();
      commit();
    }
  };

  return (
    <div style={{ position: "relative" }}>
      <div className="tag-chips" onClick={() => inputRef.current?.focus()}>
        {value.map((tag) => (
          <span key={tag} className="badge badge-open tag-chip">
            {tag}
            {!disabled && (
              <button
                type="button"
                className="tag-chip-remove"
                onClick={(e) => {
                  e.stopPropagation();
                  removeTag(tag);
                }}
                aria-label={`Remove tag ${tag}`}
              >
                ×
              </button>
            )}
          </span>
        ))}
        {!disabled && (
          <input
            ref={inputRef}
            type="text"
            className="tag-input-field"
            placeholder={value.length === 0 ? "Add tags, comma-separated…" : ""}
            value={inputValue}
            onChange={(e) => {
              setInputValue(e.target.value);
              setActiveIndex(-1);
            }}
            onKeyDown={onKeyDown}
            onBlur={commit}
            disabled={disabled}
          />
        )}
      </div>
      {filtered.length > 0 && (
        <ul className="tag-suggestion-dropdown" role="listbox">
          {filtered.map((s, i) => (
            <li
              key={s}
              role="option"
              aria-selected={i === activeIndex}
              className={`tag-suggestion-item${i === activeIndex ? " active" : ""}`}
              // mouseDown fires before onBlur, preventDefault keeps focus on input
              onMouseDown={(e) => {
                e.preventDefault();
                addTag(s);
              }}
            >
              {s}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
