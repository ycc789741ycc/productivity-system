import { screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../test/utils";
import { FlashcardStatsPage } from "./FlashcardStatsPage";

const fetchMock = vi.fn();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function respond(body: unknown) {
  fetchMock.mockResolvedValue(
    new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } }),
  );
}

const EMPTY_OVERALL = {
  days: [],
  total_reviews: 0,
  got_it_count: 0,
  forgot_count: 0,
  streak: 0,
  completed_count: 0,
};

describe("FlashcardStatsPage", () => {
  it("shows overall numbers, not per-tag sums", async () => {
    respond({
      window_days: 7,
      // One card tagged twice: per tag the two reviews appear under both tags.
      tags: [
        { tag: "json", days: [], total_reviews: 2, got_it_count: 1, streak: 1 },
        { tag: "postgres", days: [], total_reviews: 2, got_it_count: 1, streak: 1 },
      ],
      overall: {
        ...EMPTY_OVERALL,
        total_reviews: 2,
        got_it_count: 1,
        forgot_count: 1,
        streak: 1,
        completed_count: 3,
      },
    });
    renderWithProviders(<FlashcardStatsPage />);

    const reviews = await screen.findByText("Reviews");
    expect(reviews.nextElementSibling).toHaveTextContent("2");
    expect(screen.getByText("50%")).toBeInTheDocument();
    expect(screen.getByText("1 got it · 1 forgot")).toBeInTheDocument();
    expect(screen.getByText("1 day")).toBeInTheDocument();
    expect(screen.getByText("Completed").nextElementSibling).toHaveTextContent("3");
    expect(screen.getByText("postgres")).toBeInTheDocument();
  });

  it("shows the empty state when nothing was reviewed", async () => {
    respond({ window_days: 7, tags: [], overall: EMPTY_OVERALL });
    renderWithProviders(<FlashcardStatsPage />);
    expect(await screen.findByText("No reviews yet")).toBeInTheDocument();
  });
});
