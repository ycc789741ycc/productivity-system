import { useEffect, useId, useState } from "react";

import { getSizedSvg } from "./svgSize";

interface Props {
  source: string;
}

type Mermaid = (typeof import("mermaid"))["default"];

let loading: Promise<Mermaid> | null = null;

// Mermaid is large, so it loads only when a page has a diagram. `strict`
// escapes labels and turns off click handlers; SVG-only labels keep HTML out
// of the drawing (ADR 0012).
function loadMermaid(): Promise<Mermaid> {
  loading ??= import("mermaid").then(({ default: mermaid }) => {
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: "strict",
      htmlLabels: false,
      flowchart: { htmlLabels: false },
    });
    return mermaid;
  });
  return loading;
}

type State =
  | { kind: "pending" }
  | { kind: "drawn"; url: string; width?: number; height?: number }
  | { kind: "failed" };

/**
 * Draws a ```mermaid block. The SVG is shown as an image, never inserted into
 * the page, so nothing in it can run or load other resources; until it is
 * drawn, or if the source doesn't parse, the source shows as code.
 */
export function MermaidDiagram({ source }: Props) {
  const id = `mermaid-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [state, setState] = useState<State>({ kind: "pending" });
  const [isFullSize, setFullSize] = useState(false);

  useEffect(() => {
    let isCurrent = true;
    setState({ kind: "pending" });
    loadMermaid()
      .then((mermaid) => mermaid.render(id, source))
      .then(({ svg }) => {
        if (!isCurrent) return;
        const sized = getSizedSvg(svg);
        setState({
          kind: "drawn",
          url: `data:image/svg+xml;charset=utf-8,${encodeURIComponent(sized?.svg ?? svg)}`,
          width: sized?.width,
          height: sized?.height,
        });
      })
      .catch(() => {
        if (isCurrent) setState({ kind: "failed" });
      });
    return () => {
      isCurrent = false;
    };
  }, [id, source]);

  if (state.kind === "drawn") {
    return (
      <figure className={isFullSize ? "mermaid-diagram is-full-size" : "mermaid-diagram"}>
        {/* Fits the column (and a screen's height) until clicked; at full
            size, a wide or tall diagram scrolls inside its frame. */}
        <button
          type="button"
          className="mermaid-diagram-frame"
          onClick={() => setFullSize((v) => !v)}
          aria-pressed={isFullSize}
          title={isFullSize ? "Fit to the page" : "Show at full size"}
        >
          <img src={state.url} alt="Diagram" width={state.width} height={state.height} />
        </button>
        <details>
          <summary>Diagram source</summary>
          <pre>
            <code>{source}</code>
          </pre>
        </details>
      </figure>
    );
  }
  return (
    <figure className="mermaid-diagram is-source">
      <pre>
        <code>{source}</code>
      </pre>
      <figcaption className="muted">
        {state.kind === "failed" ? "This diagram could not be drawn." : "Drawing diagram…"}
      </figcaption>
    </figure>
  );
}
