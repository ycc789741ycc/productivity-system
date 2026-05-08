import { screen, waitFor } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../test/utils";
import { NewsDetailPage } from "./NewsDetailPage";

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

const SUBSCRIPTION_ID = "22222222-2222-2222-2222-222222222222";

describe("NewsDetailPage", () => {
  it("renders posts with summary bullets", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        subscription: {
          id: SUBSCRIPTION_ID,
          name: "Daily News",
          source_url: "https://news.example.com/",
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          last_fetched_at: new Date().toISOString(),
          last_error: null,
        },
        posts: [
          {
            id: "33333333-3333-3333-3333-333333333333",
            subscription_id: SUBSCRIPTION_ID,
            url: "https://news.example.com/post-a",
            title: "Headline A",
            excerpt: "An interesting excerpt about A.",
            summary_bullets: ["Key point one", "Key point two"],
            published_at: null,
            fetched_at: new Date().toISOString(),
          },
        ],
        ai_provider: "claude",
        ai_model: "claude-haiku-4-5",
      }),
    );

    renderWithProviders(
      <Routes>
        <Route path="/news/:id" element={<NewsDetailPage />} />
      </Routes>,
      { initialEntries: [`/news/${SUBSCRIPTION_ID}`] },
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: "Daily News" })).toBeInTheDocument();
    });
    expect(screen.getByText("Key point one")).toBeInTheDocument();
    expect(screen.getByText("Key point two")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Headline A" })).toHaveAttribute(
      "href",
      "https://news.example.com/post-a",
    );
  });

  it("shows the empty-state when the subscription has no posts", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        subscription: {
          id: SUBSCRIPTION_ID,
          name: "Empty Feed",
          source_url: "https://empty.example.com/",
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          last_fetched_at: null,
          last_error: null,
        },
        posts: [],
        ai_provider: "none",
        ai_model: null,
      }),
    );

    renderWithProviders(
      <Routes>
        <Route path="/news/:id" element={<NewsDetailPage />} />
      </Routes>,
      { initialEntries: [`/news/${SUBSCRIPTION_ID}`] },
    );

    expect(await screen.findByText(/No posts yet/i)).toBeInTheDocument();
  });
});
