import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { EstimatePicker } from "./EstimatePicker";

describe("EstimatePicker", () => {
  it("marks the current size and picks another in one tap", async () => {
    const onChange = vi.fn();
    render(<EstimatePicker value={240} onChange={onChange} />);

    expect(screen.getByRole("button", { name: "4 h" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "None" })).toHaveAttribute("aria-pressed", "false");

    await userEvent.click(screen.getByRole("button", { name: "½ h" }));
    expect(onChange).toHaveBeenCalledWith(30);
  });

  it("clears with None or by tapping the chosen size again", async () => {
    const onChange = vi.fn();
    render(<EstimatePicker value={480} onChange={onChange} />);

    await userEvent.click(screen.getByRole("button", { name: "8 h" }));
    await userEvent.click(screen.getByRole("button", { name: "None" }));
    expect(onChange.mock.calls).toEqual([[null], [null]]);
  });

  it("is labelled as a group", () => {
    render(<EstimatePicker value={null} onChange={() => {}} />);
    expect(screen.getByRole("group", { name: "Estimate (hours)" })).toBeInTheDocument();
  });
});
