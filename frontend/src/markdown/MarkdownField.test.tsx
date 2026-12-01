import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { MarkdownField } from "./MarkdownField";

function Harness({ initial = "", onSubmit }: { initial?: string; onSubmit?: () => void }) {
  const [value, setValue] = useState(initial);
  return (
    <MarkdownField
      label="Description"
      value={value}
      onChange={setValue}
      onSubmitShortcut={onSubmit}
    />
  );
}

describe("MarkdownField", () => {
  it("edits as a labelled textarea", async () => {
    render(<Harness />);

    await userEvent.type(screen.getByLabelText("Description"), "**hi**");

    expect(screen.getByLabelText("Description")).toHaveValue("**hi**");
    expect(screen.getByRole("button", { name: "Write" })).toHaveAttribute("aria-pressed", "true");
  });

  it("previews the formatted text and switches back to the source", async () => {
    render(<Harness initial={"- one\n- two"} />);

    await userEvent.click(screen.getByRole("button", { name: "Preview" }));
    const preview = screen.getByRole("region", { name: "Description preview" });
    expect(preview.querySelectorAll("li")).toHaveLength(2);
    expect(screen.queryByLabelText("Description")).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Write" }));
    expect(screen.getByLabelText("Description")).toHaveValue("- one\n- two");
  });

  it("says there is nothing to preview when empty", async () => {
    render(<Harness />);

    await userEvent.click(screen.getByRole("button", { name: "Preview" }));

    expect(screen.getByText("Nothing to preview")).toBeInTheDocument();
  });

  it("calls the submit shortcut on Ctrl+Enter but not on Enter", async () => {
    const onSubmit = vi.fn();
    render(<Harness onSubmit={onSubmit} />);
    const box = screen.getByLabelText("Description");

    await userEvent.type(box, "a{Enter}");
    expect(onSubmit).not.toHaveBeenCalled();

    await userEvent.type(box, "{Control>}{Enter}{/Control}");
    expect(onSubmit).toHaveBeenCalledOnce();
  });
});
