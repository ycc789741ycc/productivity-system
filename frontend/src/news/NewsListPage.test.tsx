import { screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../test/utils";
import { NewsListPage } from "./NewsListPage";

const fetchMock = vi.fn();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

describe("NewsListPage", () => {
  it("renders empty state and provider notice when no subscriptions exist", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ items: [], ai_provider: "none" }));

    renderWithProviders(<NewsListPage />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: "News" })).toBeInTheDocument();
    });
    expect(screen.getByText(/No subscriptions yet/i)).toBeInTheDocument();
    expect(screen.getByText(/AI summarization is disabled/i)).toBeInTheDocument();
  });

  it("renders subscriptions returned from the API", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        items: [
          {
            id: "11111111-1111-1111-1111-111111111111",
            name: "Example Blog",
            source_url: "https://example.com/",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            last_fetched_at: null,
            last_error: null,
          },
        ],
        ai_provider: "claude",
      }),
    );

    renderWithProviders(<NewsListPage />);

    expect(await screen.findByRole("link", { name: "Example Blog" })).toBeInTheDocument();
    expect(screen.queryByText(/AI summarization is disabled/i)).not.toBeInTheDocument();
  });
});
