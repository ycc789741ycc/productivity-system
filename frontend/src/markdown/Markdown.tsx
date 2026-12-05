import type { Element, ElementContent } from "hast";
import type { Root } from "mdast";
import type { ReactNode } from "react";
import ReactMarkdown, { defaultUrlTransform, type Components } from "react-markdown";
import { Link, useInRouterContext } from "react-router-dom";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";

import { createSlugger, getAtxHeadingTitle, getMaterialPath, getSlug } from "../knowledge/sections";
import { MermaidDiagram } from "./MermaidDiagram";

interface Props {
  /** Markdown source as the user typed it. */
  source: string;
  className?: string;
  /** Give ATX headings the ids `material:<id>#<slug>` links point at (ADR 0012). */
  hasHeadingIds?: boolean;
}

const MATERIAL_SCHEME = "material:";

// Raw HTML is never rendered (react-markdown escapes it without rehype-raw)
// and the default URL transform drops `javascript:` and other unsafe
// protocols, so user content needs no separate sanitizer (ADR 0011). The one
// scheme added is `material:`, which only ever becomes an in-app link to the
// library (ADR 0012).
function transformUrl(url: string): string {
  return url.startsWith(MATERIAL_SCHEME) ? url : defaultUrlTransform(url);
}

/** Sets each top-level ATX heading's id to its section slug, as the backend counts them. */
function remarkHeadingIds() {
  return (tree: Root, file: { value: unknown }) => {
    const source = String(file.value);
    const slug = createSlugger();
    for (const node of tree.children) {
      if (node.type !== "heading") continue;
      const start = node.position?.start.offset;
      const end = node.position?.end.offset;
      if (start === undefined || end === undefined) continue;
      const title = getAtxHeadingTitle(source.slice(start, end).split("\n")[0] ?? "");
      if (title === null) continue;
      node.data = { ...node.data, hProperties: { id: slug(getSlug(title)) } };
    }
  };
}

// remark-breaks keeps a single newline as a line break, so text written
// before Markdown support still reads the way it was typed.
const REMARK_PLUGINS = [remarkGfm, remarkBreaks];
const REMARK_PLUGINS_WITH_IDS = [...REMARK_PLUGINS, remarkHeadingIds];

function MaterialLink({ href, children }: { href: string; children: ReactNode }) {
  const isInRouter = useInRouterContext();
  const path = getMaterialPath(href);
  if (!path) return <span className="material-link is-broken">{children}</span>;
  return isInRouter ? (
    <Link to={path} className="material-link">
      {children}
    </Link>
  ) : (
    <a href={path} className="material-link">
      {children}
    </a>
  );
}

function getText(nodes: ElementContent[]): string {
  return nodes
    .map((n) => (n.type === "text" ? n.value : "children" in n ? getText(n.children) : ""))
    .join("");
}

/** The source of a ```mermaid block, or null for any other `pre`. */
function getMermaidSource(pre: Element | undefined): string | null {
  const code = pre?.children.find(
    (c): c is Element => c.type === "element" && c.tagName === "code",
  );
  const classes = code?.properties.className;
  if (!code || !Array.isArray(classes) || !classes.includes("language-mermaid")) return null;
  return getText(code.children).trim();
}

const COMPONENTS: Components = {
  a: ({ href, title, children }) =>
    href?.startsWith(MATERIAL_SCHEME) ? (
      <MaterialLink href={href}>{children}</MaterialLink>
    ) : (
      <a href={href} title={title} target="_blank" rel="noopener noreferrer">
        {children}
      </a>
    ),
  // Remote images would load third-party URLs (tracking) and attachments
  // are out of scope, so an image shows as its alt text.
  img: ({ alt }) => <span className="markdown-image-alt">{alt ? `[${alt}]` : "[image]"}</span>,
  pre: ({ node, children }) => {
    const mermaid = getMermaidSource(node);
    return mermaid === null ? <pre>{children}</pre> : <MermaidDiagram source={mermaid} />;
  },
};

/** Renders user-authored Markdown (GitHub flavoured) safely. */
export function Markdown({ source, className, hasHeadingIds = false }: Props) {
  return (
    <div className={className ? `markdown ${className}` : "markdown"}>
      <ReactMarkdown
        remarkPlugins={hasHeadingIds ? REMARK_PLUGINS_WITH_IDS : REMARK_PLUGINS}
        components={COMPONENTS}
        urlTransform={transformUrl}
      >
        {source}
      </ReactMarkdown>
    </div>
  );
}
