import { Link } from "react-router-dom";

import type { Citation } from "./types";

interface Props {
  citation: Citation;
  prefix: string;
  /** Show the section as it read when the question was written. */
  hasExcerpt?: boolean;
}

/** Points a test question or a missed answer at the material it draws on. */
export function CitationLink({ citation, prefix, hasExcerpt = false }: Props) {
  const path = `/knowledge/${citation.material_id}${citation.section ? `#${citation.section}` : ""}`;
  const name = citation.section_title
    ? `${citation.material_title} § ${citation.section_title}`
    : citation.material_title;
  return (
    <span className="citation-link">
      {prefix} <Link to={path}>{name}</Link>
      {hasExcerpt && citation.excerpt ? (
        <details className="citation-excerpt">
          <summary>What it said</summary>
          <p>{citation.excerpt}</p>
        </details>
      ) : null}
    </span>
  );
}
