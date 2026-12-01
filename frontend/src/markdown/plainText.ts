import type { Nodes } from "mdast";
import { fromMarkdown } from "mdast-util-from-markdown";
import { gfmFromMarkdown } from "mdast-util-gfm";
import { toString } from "mdast-util-to-string";
import { gfm } from "micromark-extension-gfm";

// Each of these holds one run of text; everything else is a container.
const TEXT_BLOCKS = new Set(["paragraph", "heading", "tableCell", "code", "html"]);

function collectBlocks(node: Nodes, out: string[]): void {
  if (node.type === "image") {
    if (node.alt) out.push(node.alt);
    return;
  }
  if (TEXT_BLOCKS.has(node.type)) {
    out.push(toString(node, { includeImageAlt: true }));
    return;
  }
  if ("children" in node) {
    for (const child of node.children) collectBlocks(child, out);
  }
}

/**
 * Flattens Markdown to one line of plain text, for places that show an
 * excerpt or a label (board cards, list rows, aria-labels) rather than
 * the formatted content.
 */
export function getPlainText(source: string): string {
  const tree = fromMarkdown(source, {
    extensions: [gfm()],
    mdastExtensions: [gfmFromMarkdown()],
  });
  const blocks: string[] = [];
  collectBlocks(tree, blocks);
  return blocks.join(" ").replace(/\s+/g, " ").trim();
}
