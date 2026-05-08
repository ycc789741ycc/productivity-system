import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StatusBadge } from "./StatusBadge";

describe("StatusBadge", () => {
  it("renders the status text and an accessible label", () => {
    render(<StatusBadge status="Doing" />);
    const el = screen.getByLabelText("status Doing");
    expect(el).toHaveTextContent("Doing");
  });
});
