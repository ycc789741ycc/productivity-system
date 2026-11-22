import { useCallback, useState } from "react";
import { useSearchParams } from "react-router-dom";

import type { TicketSort } from "./types";

const STORAGE_KEY = "board-sort";

export function parseTicketSort(value: string | null | undefined): TicketSort | null {
  return value === "due" || value === "newest" ? value : null;
}

function readStoredSort(): TicketSort | null {
  try {
    return parseTicketSort(window.localStorage.getItem(STORAGE_KEY));
  } catch {
    // Storage can be blocked (private window); the default order is fine.
    return null;
  }
}

function writeStoredSort(sort: TicketSort): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, sort);
  } catch {
    // Remembering the choice is a convenience; the URL still carries it.
  }
}

/** The board's order: `?sort=` first, then the last choice, else newest. */
export function useBoardSort(): [TicketSort, (sort: TicketSort) => void] {
  const [searchParams, setSearchParams] = useSearchParams();
  const [stored] = useState(readStoredSort);
  const sort = parseTicketSort(searchParams.get("sort")) ?? stored ?? "newest";

  const updateSort = useCallback(
    (next: TicketSort) => {
      writeStoredSort(next);
      setSearchParams(
        (params) => {
          const updated = new URLSearchParams(params);
          if (next === "newest") updated.delete("sort");
          else updated.set("sort", next);
          return updated;
        },
        { replace: true },
      );
    },
    [setSearchParams],
  );
  return [sort, updateSort];
}
