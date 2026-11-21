interface Props {
  size?: number;
  /** Accessible name; omit when the mark sits next to visible app-name text. */
  label?: string;
}

/**
 * The app icon: a ticket card stacked over a flashcard, marked done.
 * Kept in sync with public/favicon.svg.
 */
export function AppMark({ size = 28, label }: Props) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      focusable="false"
    >
      <rect width="64" height="64" rx="15" fill="#15171C" />
      <rect
        x="22"
        y="11"
        width="28"
        height="36"
        rx="5"
        fill="#7C8CE6"
        transform="rotate(10 36 29)"
      />
      <rect x="14" y="17" width="28" height="36" rx="5" fill="#FFFFFF" />
      <path
        d="M21 36l5.5 5.5L36 30"
        stroke="#3448C5"
        strokeWidth="4.5"
        fill="none"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
