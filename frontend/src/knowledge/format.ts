import type { ReadState } from "./types";

export const READ_STATE_LABEL: Record<ReadState, string> = {
  unread: "Unread",
  read: "Read",
  updated: "Updated since read",
};

export function formatDate(value: string): string {
  return new Date(value).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

/** The host of a source URL, for a compact label. */
export function getHost(url: string): string {
  try {
    return new URL(url).host.replace(/^www\./, "");
  } catch {
    return url;
  }
}
