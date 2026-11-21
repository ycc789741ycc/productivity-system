import { useEffect, useId, useRef, useState } from "react";

import { Icon } from "./Icon";

export interface RowMenuItem {
  label: string;
  onSelect: () => void;
  disabled?: boolean;
  isDanger?: boolean;
}

interface Props {
  /** Accessible name for the trigger, e.g. "Actions for <card>". */
  label: string;
  items: RowMenuItem[];
}

/** A "⋯" button that opens a small action menu. Closes on outside click or Escape. */
export function RowMenu({ label, items }: Props) {
  const [isOpen, setIsOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const menuId = useId();

  useEffect(() => {
    if (!isOpen) return;
    const onPointer = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setIsOpen(false);
    };
    document.addEventListener("mousedown", onPointer);
    return () => document.removeEventListener("mousedown", onPointer);
  }, [isOpen]);

  return (
    <div
      className="row-menu"
      ref={rootRef}
      onKeyDown={(e) => {
        if (e.key === "Escape") setIsOpen(false);
      }}
    >
      <button
        type="button"
        className="ghost icon-button"
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={isOpen}
        aria-controls={isOpen ? menuId : undefined}
        onClick={() => setIsOpen((v) => !v)}
      >
        <Icon name="more" size={18} />
      </button>
      {isOpen ? (
        <div className="row-menu-list" role="menu" id={menuId}>
          {items.map((item) => (
            <button
              key={item.label}
              type="button"
              role="menuitem"
              className={item.isDanger ? "row-menu-item is-danger" : "row-menu-item"}
              disabled={item.disabled}
              onClick={() => {
                setIsOpen(false);
                item.onSelect();
              }}
            >
              {item.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
