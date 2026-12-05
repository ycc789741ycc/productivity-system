import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Markdown } from "./Markdown";
import { getSizedSvg } from "./svgSize";

const mermaid = vi.hoisted(() => ({
  initialize: vi.fn(),
  render: vi.fn(),
}));

vi.mock("mermaid", () => ({ default: mermaid }));

afterEach(() => vi.clearAllMocks());

const SOURCE = "```mermaid\nflowchart LR\n  A --> B\n```";

describe("Mermaid diagrams", () => {
  it("draws a mermaid block as an image, strictly, without HTML labels", async () => {
    mermaid.render.mockResolvedValue({
      svg: '<svg xmlns="http://www.w3.org/2000/svg"><text>A</text></svg>',
    });

    const { container } = render(<Markdown source={SOURCE} />);

    const image = await screen.findByRole("img", { name: "Diagram" });
    expect(image.getAttribute("src")).toMatch(/^data:image\/svg\+xml;charset=utf-8,%3Csvg/);
    expect(container.querySelector(".markdown svg")).toBeNull();
    expect(mermaid.render).toHaveBeenCalledWith(expect.any(String), "flowchart LR\n  A --> B");
    expect(mermaid.initialize).toHaveBeenCalledWith(
      expect.objectContaining({ securityLevel: "strict", htmlLabels: false }),
    );
  });

  it("shows the source when the diagram does not parse", async () => {
    mermaid.render.mockRejectedValue(new Error("Parse error"));

    render(<Markdown source={SOURCE} />);

    expect(await screen.findByText("This diagram could not be drawn.")).toBeVisible();
    expect(screen.getByText(/flowchart LR/)).toBeVisible();
  });

  it("leaves other code blocks alone", () => {
    const { container } = render(<Markdown source={"```sql\nSELECT 1;\n```"} />);

    expect(container.querySelector("pre code")?.textContent).toBe("SELECT 1;\n");
    expect(mermaid.render).not.toHaveBeenCalled();
  });

  it("gives the image the diagram's natural size, fit to the page until clicked", async () => {
    mermaid.render.mockResolvedValue({
      svg: '<svg xmlns="http://www.w3.org/2000/svg" width="100%" style="max-width: 538px;" viewBox="0 0 538.5 174"><text>A</text></svg>',
    });
    render(<Markdown source={SOURCE} />);

    const image = await screen.findByRole("img", { name: "Diagram" });
    expect(image).toHaveAttribute("width", "539");
    expect(image).toHaveAttribute("height", "174");
    const svg = decodeURIComponent(image.getAttribute("src")!.split(",")[1]!);
    expect(svg).toContain('width="539"');
    expect(svg).not.toContain("100%");

    const frame = screen.getByRole("button", { name: "Diagram" });
    expect(frame).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(frame);
    expect(frame).toHaveAttribute("aria-pressed", "true");
    expect(frame.closest("figure")).toHaveClass("is-full-size");
  });
});

describe("getSizedSvg", () => {
  it("leaves an SVG without a usable viewBox alone", () => {
    expect(getSizedSvg('<svg xmlns="http://www.w3.org/2000/svg" width="100%"></svg>')).toBeNull();
    expect(getSizedSvg("<p>not svg</p>")).toBeNull();
  });
});
