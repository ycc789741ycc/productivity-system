import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { Markdown } from "./Markdown";

describe("Markdown", () => {
  it("renders headings, emphasis, lists and inline code", () => {
    render(<Markdown source={"## Plan\n\nShip **today**:\n\n- write `tests`\n- deploy"} />);

    expect(screen.getByRole("heading", { level: 2, name: "Plan" })).toBeInTheDocument();
    expect(screen.getByText("today").tagName).toBe("STRONG");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByText("tests").tagName).toBe("CODE");
  });

  it("renders GitHub-flavoured tables and task lists", () => {
    render(<Markdown source={"| a | b |\n|---|---|\n| 1 | 2 |\n\n- [x] done\n- [ ] todo"} />);

    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getAllByRole("cell").map((c) => c.textContent)).toEqual(["1", "2"]);
    const boxes = screen.getAllByRole("checkbox");
    expect(boxes.map((b) => (b as HTMLInputElement).checked)).toEqual([true, false]);
  });

  it("keeps a single newline as a line break, like plain text written before", () => {
    const { container } = render(<Markdown source={"line one\nline two"} />);

    expect(container.querySelector("br")).not.toBeNull();
  });

  it("shows raw HTML as text instead of rendering it", () => {
    const { container } = render(
      <Markdown source={'<script>alert(1)</script>\n\n<b onclick="x()">bold</b>'} />,
    );

    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelector("[onclick]")).toBeNull();
  });

  it("drops javascript: links and opens safe links in a new tab", () => {
    render(<Markdown source={"[bad](javascript:alert(1)) [good](https://example.com)"} />);

    expect(screen.getByText("bad")).not.toHaveAttribute(
      "href",
      expect.stringContaining("javascript"),
    );
    const good = screen.getByRole("link", { name: "good" });
    expect(good).toHaveAttribute("href", "https://example.com");
    expect(good).toHaveAttribute("target", "_blank");
    expect(good).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("shows an image as its alt text without loading it", () => {
    const { container } = render(<Markdown source={"![diagram](https://tracker.example/p.png)"} />);

    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText("[diagram]")).toBeInTheDocument();
  });
});

describe("Markdown material links and sections (ADR 0012)", () => {
  const id = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";

  it("turns a material link into an in-app link to its section", () => {
    render(
      <MemoryRouter>
        <Markdown
          source={`See [MVCC § horizon](material:${id}#the-xmin-horizon) and [bad](material:x).`}
        />
      </MemoryRouter>,
    );

    const link = screen.getByRole("link", { name: "MVCC § horizon" });
    expect(link).toHaveAttribute("href", `/knowledge/${id}#the-xmin-horizon`);
    expect(link).not.toHaveAttribute("target");
    expect(screen.queryByRole("link", { name: "bad" })).toBeNull();
    expect(screen.getByText("bad")).toBeInTheDocument();
  });

  it("still drops unsafe link schemes", () => {
    render(<Markdown source={"[x](javascript:alert(1))"} />);

    expect(screen.getByText("x").getAttribute("href") ?? "").not.toContain("javascript");
  });

  it("gives ATX headings the backend's section slugs when asked", () => {
    const source =
      "## The **xmin** horizon\n\n```\n## not a heading\n```\n\n## The xmin horizon\n\nSetext\n---";
    render(<Markdown source={source} hasHeadingIds />);

    const headings = screen.getAllByRole("heading");
    expect(headings.map((h) => h.id)).toEqual(["the-xmin-horizon", "the-xmin-horizon-1", ""]);
  });

  it("leaves headings without ids by default", () => {
    render(<Markdown source={"## Plan"} />);

    expect(screen.getByRole("heading", { name: "Plan" })).not.toHaveAttribute("id");
  });
});
