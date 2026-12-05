import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Markdown } from "./Markdown";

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
});
