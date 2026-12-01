import ReactMarkdown, { type Components } from "react-markdown";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";

interface Props {
  /** Markdown source as the user typed it. */
  source: string;
  className?: string;
}

// Raw HTML is never rendered (react-markdown escapes it without rehype-raw)
// and its default URL transform drops `javascript:` and other unsafe
// protocols, so user content needs no separate sanitizer (ADR 0011).
// remark-breaks keeps a single newline as a line break, so text written
// before Markdown support still reads the way it was typed.
const REMARK_PLUGINS = [remarkGfm, remarkBreaks];

const COMPONENTS: Components = {
  a: ({ href, title, children }) => (
    <a href={href} title={title} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  ),
  // Remote images would load third-party URLs (tracking) and attachments
  // are out of scope, so an image shows as its alt text.
  img: ({ alt }) => <span className="markdown-image-alt">{alt ? `[${alt}]` : "[image]"}</span>,
};

/** Renders user-authored Markdown (GitHub flavoured) safely. */
export function Markdown({ source, className }: Props) {
  return (
    <div className={className ? `markdown ${className}` : "markdown"}>
      <ReactMarkdown remarkPlugins={REMARK_PLUGINS} components={COMPONENTS}>
        {source}
      </ReactMarkdown>
    </div>
  );
}
