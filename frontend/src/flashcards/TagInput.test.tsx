import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TagInput } from "./TagInput";

describe("TagInput", () => {
  it("adds the highlighted suggestion on Enter", async () => {
    const onChange = vi.fn();
    render(<TagInput value={[]} onChange={onChange} suggestions={["spanish", "spelling"]} />);

    await userEvent.type(screen.getByRole("textbox"), "sp{ArrowDown}{ArrowDown}{Enter}");

    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith(["spelling"]);
  });

  it("commits the typed text on Enter when no suggestion is highlighted", async () => {
    const onChange = vi.fn();
    render(<TagInput value={[]} onChange={onChange} suggestions={["spanish"]} />);

    await userEvent.type(screen.getByRole("textbox"), "sp{Enter}");

    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith(["sp"]);
  });
});
