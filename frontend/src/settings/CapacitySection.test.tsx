import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeTicketStats } from "../test/ticketStats";
import { renderWithProviders } from "../test/utils";
import { CapacitySection } from "./CapacitySection";

const fetchMock = vi.fn();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function mockApi({ capacity, velocity }: { capacity: number | null; velocity: number | null }) {
  fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url === "/api/v1/user/settings" && method === "GET") {
      return json({ weekly_capacity_hours: capacity });
    }
    if (url === "/api/v1/user/settings" && method === "PATCH") {
      const body = JSON.parse(String(init?.body)) as { weekly_capacity_hours: number | null };
      return json({ weekly_capacity_hours: body.weekly_capacity_hours });
    }
    if (url.startsWith("/api/v1/tickets/stats")) {
      return json(makeTicketStats({ velocity_hours: velocity }));
    }
    throw new Error(`unexpected request: ${method} ${url}`);
  });
}

async function findCapacityInput(): Promise<HTMLElement> {
  const input = await screen.findByLabelText("Estimated hours per week");
  // Disabled until the saved settings arrive.
  await waitFor(() => expect(input).toBeEnabled());
  return input;
}

function patchBodies(): unknown[] {
  return fetchMock.mock.calls
    .filter(([, init]) => (init as RequestInit | undefined)?.method === "PATCH")
    .map(([, init]) => JSON.parse(String((init as RequestInit).body)));
}

describe("CapacitySection", () => {
  it("saves a typed capacity", async () => {
    mockApi({ capacity: null, velocity: null });
    renderWithProviders(<CapacitySection />);

    const input = await findCapacityInput();
    await userEvent.type(input, "32");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(patchBodies()).toEqual([{ weekly_capacity_hours: 32 }]));
    expect(await screen.findByText("Saved: 32 h a week.")).toBeVisible();
    expect(screen.getByText(/suggestion appears once three weeks/)).toBeVisible();
  });

  it("offers the velocity as a suggestion", async () => {
    mockApi({ capacity: 40, velocity: 29.5 });
    renderWithProviders(<CapacitySection />);

    expect(await screen.findByText("Suggested: 30 h.")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Use 30" }));
    await waitFor(() => expect(patchBodies()).toEqual([{ weekly_capacity_hours: 30 }]));
  });

  it("rejects values out of range without saving", async () => {
    mockApi({ capacity: null, velocity: null });
    renderWithProviders(<CapacitySection />);

    await userEvent.type(await findCapacityInput(), "200");
    expect(screen.getByRole("alert")).toHaveTextContent("whole number from 1 to 168");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });
});
