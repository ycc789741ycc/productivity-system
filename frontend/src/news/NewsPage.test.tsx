import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "../test/utils";
import { NewsPage } from "./NewsPage";

describe("NewsPage", () => {
  it("renders the News heading and a coming-soon notice", () => {
    renderWithProviders(<NewsPage />);
    expect(screen.getByRole("heading", { level: 1, name: "News" })).toBeInTheDocument();
    expect(screen.getByText(/coming soon/i)).toBeInTheDocument();
  });
});
