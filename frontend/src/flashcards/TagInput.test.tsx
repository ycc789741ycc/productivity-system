import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TagInput } from "./TagInput";

function optionNames(): string[] {
  return screen.queryAllByRole("option").map((o) => o.textContent ?? "");
}

describe("TagInput", () => {
  it("lists the unused existing tags on focus, before anything is typed", async () => {
    render(
      <TagInput value={["react"]} onChange={vi.fn()} suggestions={["postgres", "react", "sql"]} />,
    );

    await userEvent.click(screen.getByRole("combobox"));

    expect(optionNames()).toEqual(["postgres", "sql"]);
  });

  it("picks an existing tag by click and keeps the list open for the next pick", async () => {
    const onChange = vi.fn();
    render(<TagInput value={[]} onChange={onChange} suggestions={["postgres", "sql"]} />);

    await userEvent.click(screen.getByRole("combobox"));
    await userEvent.click(screen.getByRole("option", { name: "sql" }));

    expect(onChange).toHaveBeenCalledWith(["sql"]);
    expect(screen.getByRole("combobox")).toHaveFocus();
    expect(screen.getByRole("listbox")).toBeInTheDocument();
  });

  it("narrows by prefix first, then substring, and offers to create a new tag", async () => {
    render(<TagInput value={[]} onChange={vi.fn()} suggestions={["postgres", "sql", "sqlite"]} />);

    await userEvent.type(screen.getByRole("combobox"), "sq");
    expect(optionNames()).toEqual(["sql", "sqlite", "Create “sq”"]);

    await userEvent.clear(screen.getByRole("combobox"));
    await userEvent.type(screen.getByRole("combobox"), "gre");
    expect(optionNames()).toEqual(["postgres", "Create “gre”"]);
  });

  it("creates a new tag from the Create option", async () => {
    const onChange = vi.fn();
    render(<TagInput value={[]} onChange={onChange} suggestions={["postgres"]} />);

    await userEvent.type(screen.getByRole("combobox"), "Indexes");
    await userEvent.click(screen.getByRole("option", { name: "Create “indexes”" }));

    expect(onChange).toHaveBeenCalledWith(["indexes"]);
  });

  it("does not offer to create a tag that already exists", async () => {
    render(<TagInput value={[]} onChange={vi.fn()} suggestions={["sql"]} />);

    await userEvent.type(screen.getByRole("combobox"), "SQL");

    expect(optionNames()).toEqual(["sql"]);
  });

  it("adds the highlighted suggestion on Enter", async () => {
    const onChange = vi.fn();
    render(<TagInput value={[]} onChange={onChange} suggestions={["spanish", "spelling"]} />);

    await userEvent.type(screen.getByRole("combobox"), "sp{ArrowDown}{ArrowDown}{Enter}");

    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith(["spelling"]);
  });

  it("commits the typed text on Enter when no suggestion is highlighted", async () => {
    const onChange = vi.fn();
    render(<TagInput value={[]} onChange={onChange} suggestions={["spanish"]} />);

    await userEvent.type(screen.getByRole("combobox"), "sp{Enter}");

    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith(["sp"]);
  });

  it("closes the list on Escape", async () => {
    render(<TagInput value={[]} onChange={vi.fn()} suggestions={["sql"]} />);

    await userEvent.click(screen.getByRole("combobox"));
    await userEvent.keyboard("{Escape}");

    expect(screen.queryByRole("listbox")).toBeNull();
  });

  it("removes the last tag on Backspace in an empty field", async () => {
    const onChange = vi.fn();
    render(<TagInput value={["a", "b"]} onChange={onChange} />);

    await userEvent.type(screen.getByRole("combobox"), "{Backspace}");

    expect(onChange).toHaveBeenCalledWith(["a"]);
  });
});
