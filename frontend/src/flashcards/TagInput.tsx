import { useId, useRef, useState } from "react";

interface Props {
  value: string[];
  onChange: (tags: string[]) => void;
  /** Existing tags offered for picking; the user can still type a new one. */
  suggestions?: string[];
  disabled?: boolean;
}

type Option = { kind: "existing"; tag: string } | { kind: "create"; tag: string };

function normalizeTag(raw: string): string {
  return raw.trim().toLowerCase();
}

function parseTags(raw: string): string[] {
  return raw.split(",").map(normalizeTag).filter(Boolean);
}

/**
 * Tag chips plus a combobox: focusing it lists the existing tags to pick
 * from, typing narrows that list, and text matching no existing tag is
 * offered as a new one. Comma-separated text adds several at once.
 */
export function TagInput({ value, onChange, suggestions = [], disabled }: Props) {
  const [inputValue, setInputValue] = useState("");
  const [isOpen, setIsOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const inputRef = useRef<HTMLInputElement>(null);
  const listboxId = useId();

  const query = normalizeTag(inputValue);
  const available = suggestions.filter((s) => !value.includes(s));
  // Prefix matches first, then anywhere in the tag.
  const matches = query
    ? [
        ...available.filter((s) => s.startsWith(query)),
        ...available.filter((s) => !s.startsWith(query) && s.includes(query)),
      ]
    : available;
  const canCreate =
    query.length > 0 &&
    !inputValue.includes(",") &&
    !suggestions.includes(query) &&
    !value.includes(query);
  const options: Option[] = [
    ...matches.map((tag): Option => ({ kind: "existing", tag })),
    ...(canCreate ? [{ kind: "create", tag: query } satisfies Option] : []),
  ];
  const isListVisible = isOpen && options.length > 0;

  const addTags = (tags: string[]) => {
    const fresh = tags.filter((t, i) => !value.includes(t) && tags.indexOf(t) === i);
    if (fresh.length > 0) onChange([...value, ...fresh]);
    setInputValue("");
    setActiveIndex(-1);
  };

  const commit = () => {
    if (inputValue.trim()) addTags(parseTags(inputValue));
  };

  const removeTag = (tag: string) => {
    onChange(value.filter((t) => t !== tag));
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setIsOpen(true);
      setActiveIndex((i) => Math.min(i + 1, options.length - 1));
      return;
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((i) => Math.max(i - 1, -1));
      return;
    }
    if (e.key === "Escape") {
      setIsOpen(false);
      setActiveIndex(-1);
      return;
    }
    const lastTag = value[value.length - 1];
    if (e.key === "Backspace" && inputValue === "" && lastTag !== undefined) {
      removeTag(lastTag);
      return;
    }
    if (e.key === "Enter") {
      // Enter never submits the surrounding form; it adds a tag.
      e.preventDefault();
      // Indexing with -1 (nothing highlighted) also yields undefined.
      const highlighted = isListVisible ? options[activeIndex] : undefined;
      if (highlighted) addTags([highlighted.tag]);
      else commit();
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
            role="combobox"
            aria-expanded={isListVisible}
            aria-controls={listboxId}
            aria-autocomplete="list"
            aria-activedescendant={
              isListVisible && activeIndex >= 0 ? `${listboxId}-${activeIndex}` : undefined
            }
            className="tag-input-field"
            placeholder={value.length === 0 ? "Pick a tag or type a new one…" : ""}
            value={inputValue}
            onChange={(e) => {
              setInputValue(e.target.value);
              setIsOpen(true);
              setActiveIndex(-1);
            }}
            onFocus={() => setIsOpen(true)}
            onKeyDown={onKeyDown}
            onBlur={() => {
              setIsOpen(false);
              commit();
            }}
            disabled={disabled}
          />
        )}
      </div>
      {isListVisible && (
        <ul id={listboxId} className="tag-suggestion-dropdown" role="listbox">
          {options.map((option, i) => (
            <li
              key={`${option.kind}:${option.tag}`}
              id={`${listboxId}-${i}`}
              role="option"
              aria-selected={i === activeIndex}
              className={`tag-suggestion-item${i === activeIndex ? " active" : ""}${
                option.kind === "create" ? " tag-suggestion-create" : ""
              }`}
              // mouseDown fires before onBlur; preventDefault keeps focus on the
              // input so several tags can be picked in a row.
              onMouseDown={(e) => {
                e.preventDefault();
                addTags([option.tag]);
              }}
            >
              {option.kind === "create" ? `Create “${option.tag}”` : option.tag}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
