import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { RowMenu } from "./RowMenu";

describe("RowMenu", () => {
  it("opens on click, runs the chosen action and closes", async () => {
    const onEdit = vi.fn();
    render(<RowMenu label="Actions for card" items={[{ label: "Edit", onSelect: onEdit }]} />);

    const trigger = screen.getByRole("button", { name: "Actions for card" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");

    await userEvent.click(screen.getByRole("menuitem", { name: "Edit" }));
    expect(onEdit).toHaveBeenCalledOnce();
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("closes on Escape without running anything", async () => {
    const onDelete = vi.fn();
    render(<RowMenu label="Actions" items={[{ label: "Delete", onSelect: onDelete }]} />);
    await userEvent.click(screen.getByRole("button", { name: "Actions" }));
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).toBeNull();
    expect(onDelete).not.toHaveBeenCalled();
  });
});
