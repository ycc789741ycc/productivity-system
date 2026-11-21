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
          : jsonResponse({ id: "c1" }, 201),
      ),
    );
    renderWithProviders(<FlashcardQuickAdd />);

    const add = screen.getByRole("button", { name: "Add card" });
    expect(add).toBeDisabled();

    await userEvent.type(screen.getByLabelText("Front"), "What does VACUUM do?");
    await userEvent.click(screen.getByRole("button", { name: "Draft" }));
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
