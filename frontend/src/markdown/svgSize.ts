/**
 * Gives Mermaid's SVG its natural size. Mermaid writes `width="100%"` with a
 * `max-width` style and no height, which inside an <img> leaves the image no
 * intrinsic size, so browsers fall back to a default box and the diagram
 * comes out squeezed or blown up. The viewBox holds the real size.
 */
export function getSizedSvg(svg: string): { svg: string; width: number; height: number } | null {
  const doc = new DOMParser().parseFromString(svg, "image/svg+xml");
  const root = doc.documentElement;
  const box = (root.getAttribute("viewBox") ?? "")
    .trim()
    .split(/[\s,]+/)
    .map(Number);
  const [width, height] = [box[2] ?? NaN, box[3] ?? NaN];
  if (root.nodeName !== "svg" || !(width > 0) || !(height > 0)) return null;
  root.setAttribute("width", String(Math.ceil(width)));
  root.setAttribute("height", String(Math.ceil(height)));
  root.style.removeProperty("max-width");
  return {
    svg: new XMLSerializer().serializeToString(root),
    width: Math.ceil(width),
    height: Math.ceil(height),
  };
}
