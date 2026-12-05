import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppShell } from "./AppShell";
import { renderWithProviders } from "./test/utils";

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

const SESSION = {
  session: {
    created_at: "2026-11-21T00:00:00Z",
    last_seen_at: "2026-11-21T00:00:00Z",
    expires_at: "2026-11-28T00:00:00Z",
  },
  user: { id: "u1", username: "casey", created_at: "2026-01-01T00:00:00Z" },
};

function renderShell(path: string) {
  return renderWithProviders(
    <Routes>
      <Route element={<AppShell />}>
        <Route path="*" element={<p>page body</p>} />
      </Route>
    </Routes>,
    { initialEntries: [path] },
  );
}

describe("AppShell", () => {
  it("shows the sidebar with work and learn sections and badges due cards", async () => {
    fetchMock.mockImplementation((url: string) =>
      Promise.resolve(
        url.includes("/sessions/current")
          ? jsonResponse(SESSION)
          : jsonResponse({ items: [], total: 3 }),
      ),
    );

    renderShell("/tickets/timeline");

    const nav = await screen.findByRole("navigation", { name: "Primary" });
    for (const name of [/Board/, /Timeline/, /Archive/, /Library/, /Stats/]) {
      expect(screen.getByRole("link", { name })).toBeInTheDocument();
    }
    expect(nav).toBeInTheDocument();
    expect(await screen.findByLabelText("3 due")).toBeInTheDocument();
    expect(screen.getByText("casey")).toBeInTheDocument();
  });

  it("badges open answers waiting to be evaluated", async () => {
    fetchMock.mockImplementation((url: string) =>
      Promise.resolve(
        url.includes("/sessions/current")
          ? jsonResponse(SESSION)
          : url.includes("/learning-evaluations")
            ? jsonResponse({ items: [{}, {}] })
            : url.includes("/materials?read=unread")
              ? jsonResponse({ items: [{}], total: 4 })
              : jsonResponse({ items: [], total: 0 }),
      ),
    );

    renderShell("/learn");

    expect(await screen.findByLabelText("2 to evaluate")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Materials/ })).toHaveAttribute("href", "/knowledge");
    expect(screen.getByLabelText("4 unread")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Goals/ })).toHaveAttribute("aria-current", "page");
  });

  it("marks only the current view's link as active", async () => {
    fetchMock.mockImplementation((url: string) =>
      Promise.resolve(
        url.includes("/sessions/current")
          ? jsonResponse(SESSION)
          : jsonResponse({ items: [], total: 0 }),
      ),
    );

    renderShell("/tickets/timeline");

    const timeline = await screen.findByRole("link", { name: /Timeline/ });
    expect(timeline).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: /Board/ })).not.toHaveAttribute("aria-current");
    expect(screen.queryByText(/due$/)).toBeNull();
  });

  it("renders the page without the sidebar when signed out", async () => {
    fetchMock.mockResolvedValue(jsonResponse({ detail: "Not authenticated" }, 401));

    renderShell("/login");

    expect(await screen.findByText("page body")).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Primary" })).toBeNull();
  });
});
