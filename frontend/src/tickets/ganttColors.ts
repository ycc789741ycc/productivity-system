import type { TicketStatus } from "./types";

// Mirrors the --status-* tokens in styles.css; SVG presentation attributes
// can't read CSS custom properties.
export const STATUS_COLORS: Record<TicketStatus, { bar: string; stroke: string; text: string }> = {
  Open: { bar: "#f1f2f5", stroke: "#8a909c", text: "#3a3f4b" },
  Doing: { bar: "#dce7fd", stroke: "#2f6feb", text: "#1a3f8f" },
  Done: { bar: "#d9efe3", stroke: "#1e7f4f", text: "#145234" },
  Failed: { bar: "#fde6d8", stroke: "#c2410c", text: "#7c2d0a" },
};
