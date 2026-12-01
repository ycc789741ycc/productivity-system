import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../test/utils";
import { FlashcardQuickAdd } from "./FlashcardQuickAdd";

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

describe("FlashcardQuickAdd", () => {
  it("drafts the back, then adds the card and clears the row", async () => {
    fetchMock.mockImplementation((url: string) =>
      Promise.resolve(
        url.endsWith("/generate-answer")
          ? jsonResponse({ back: "reclaims dead tuples" })
          : url === "/api/v1/user/settings"
            ? jsonResponse({ news_ai_enabled: true })
            : jsonResponse({ id: "c1" }, 201),
      ),
    );
    renderWithProviders(<FlashcardQuickAdd />);

    const add = screen.getByRole("button", { name: "Add card" });
    expect(add).toBeDisabled();

    await userEvent.type(screen.getByLabelText("Front"), "What does VACUUM do?");
    await userEvent.click(await screen.findByRole("button", { name: "Draft" }));
    expect(await screen.findByDisplayValue("reclaims dead tuples")).toBeInTheDocument();

    await userEvent.click(add);
    await waitFor(() => expect(screen.getByLabelText("Front")).toHaveValue(""));

    const createCall = fetchMock.mock.calls.find(([u]) => (u as string) === "/api/v1/flashcards");
    expect(createCall).toBeDefined();
    expect(JSON.parse((createCall![1] as RequestInit).body as string)).toEqual({
      front: "What does VACUUM do?",
      back: "reclaims dead tuples",
      max_iterations: 5,
    });
  });
});

function createBody(): unknown {
  const call = fetchMock.mock.calls.find(
    ([u, init]) =>
      (u as string) === "/api/v1/flashcards" &&
      (init as RequestInit | undefined)?.method === "POST",
  );
  expect(call).toBeDefined();
  return JSON.parse((call![1] as RequestInit).body as string);
}

describe("FlashcardQuickAdd tags", () => {
  beforeEach(() => {
    fetchMock.mockImplementation((url: string) =>
      Promise.resolve(
        url === "/api/v1/user/settings"
          ? jsonResponse({ news_ai_enabled: false })
          : url === "/api/v1/flashcards/tags"
            ? jsonResponse({ tags: ["postgres", "react"] })
            : jsonResponse({ id: "c1" }, 201),
      ),
    );
  });

  it("sends the tags with the card and keeps them for the next card", async () => {
    renderWithProviders(<FlashcardQuickAdd />);

    await userEvent.type(screen.getByLabelText("Front"), "What does VACUUM do?");
    await userEvent.type(screen.getByLabelText("Back"), "reclaims dead tuples");
    await userEvent.type(screen.getByLabelText("Tags"), "Postgres, internals{Enter}");
    await userEvent.click(screen.getByRole("button", { name: "Add card" }));

    await waitFor(() => expect(screen.getByLabelText("Front")).toHaveValue(""));
    expect(createBody()).toEqual({
      front: "What does VACUUM do?",
      back: "reclaims dead tuples",
      max_iterations: 5,
      tags: ["postgres", "internals"],
    });
    expect(screen.getByLabelText("Back")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Remove tag postgres" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove tag internals" })).toBeInTheDocument();
  });

  it("picks an existing tag from the list without typing it", async () => {
    renderWithProviders(<FlashcardQuickAdd />);

    await userEvent.type(screen.getByLabelText("Front"), "Q");
    await userEvent.type(screen.getByLabelText("Back"), "A");
    await userEvent.click(screen.getByLabelText("Tags"));
    await userEvent.click(await screen.findByRole("option", { name: "react" }));
    await userEvent.click(screen.getByRole("button", { name: "Add card" }));

    await waitFor(() => expect(screen.getByLabelText("Front")).toHaveValue(""));
    expect(createBody()).toMatchObject({ tags: ["react"] });
  });

  it("keeps a typed tag that was not committed with Enter", async () => {
    renderWithProviders(<FlashcardQuickAdd />);

    await userEvent.type(screen.getByLabelText("Front"), "Q");
    await userEvent.type(screen.getByLabelText("Back"), "A");
    await userEvent.type(screen.getByLabelText("Tags"), "react");
    await userEvent.click(screen.getByRole("button", { name: "Add card" }));

    await waitFor(() => expect(screen.getByLabelText("Front")).toHaveValue(""));
    expect(createBody()).toMatchObject({ tags: ["react"] });
  });

  it("starts with the list's tag filter and adds a newly picked one", async () => {
    const { rerender } = renderWithProviders(<FlashcardQuickAdd filterTag="postgres" />);
    expect(screen.getByRole("button", { name: "Remove tag postgres" })).toBeInTheDocument();

    rerender(<FlashcardQuickAdd filterTag="react" />);
    expect(screen.getByRole("button", { name: "Remove tag postgres" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove tag react" })).toBeInTheDocument();
  });

  it("omits tags when none are set", async () => {
    renderWithProviders(<FlashcardQuickAdd />);

    await userEvent.type(screen.getByLabelText("Front"), "Q");
    await userEvent.type(screen.getByLabelText("Back"), "A{Control>}{Enter}{/Control}");

    await waitFor(() => expect(screen.getByLabelText("Front")).toHaveValue(""));
    expect(createBody()).not.toHaveProperty("tags");
  });

  it("keeps Enter in the back as a new line, for multi-line Markdown answers", async () => {
    renderWithProviders(<FlashcardQuickAdd />);

    await userEvent.type(screen.getByLabelText("Front"), "Q");
    await userEvent.type(screen.getByLabelText("Back"), "- one{Enter}- two");

    expect(screen.getByLabelText("Back")).toHaveValue("- one\n- two");
    expect(screen.getByLabelText("Front")).toHaveValue("Q");
  });
});

describe("FlashcardQuickAdd without AI drafting", () => {
  it("hides Draft when drafting is switched off in Settings", async () => {
    fetchMock.mockImplementation((url: string) =>
      Promise.resolve(
        url === "/api/v1/user/settings"
          ? jsonResponse({ news_ai_enabled: false })
          : jsonResponse({ detail: "unexpected" }, 500),
      ),
    );
    renderWithProviders(<FlashcardQuickAdd />);
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith("/api/v1/user/settings", expect.anything()),
    );
    expect(screen.queryByRole("button", { name: "Draft" })).toBeNull();
    expect(screen.getByLabelText("Back")).toHaveAttribute("placeholder", "Answer");
  });
});
