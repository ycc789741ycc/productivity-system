import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../test/utils";
import { SettingsPage } from "./SettingsPage";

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

const SETTINGS_NO_KEY = {
  news_ai_enabled: true,
  news_ai_provider: null,
  news_ai_model: null,
  news_ai_base_url: null,
  effective_provider: "none",
  effective_model: null,
  api_key_configured: false,
  api_key_last4: null,
  available_models: {
    claude: ["claude-haiku-4-5", "claude-sonnet-4-6", "claude-opus-4-7"],
    openai: ["gpt-4o-mini", "gpt-4o", "gpt-4-turbo"],
  },
  updated_at: null,
};

describe("SettingsPage", () => {
  it("renders current settings and shows 'Not configured' for the key", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(SETTINGS_NO_KEY));

    renderWithProviders(<SettingsPage />);

    expect(await screen.findByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
    expect(await screen.findByText("Not configured")).toBeInTheDocument();
  });

  it("submits provider + key and clears the key field on success", async () => {
    const updated = {
      ...SETTINGS_NO_KEY,
      news_ai_provider: "claude",
      effective_provider: "claude",
      api_key_configured: true,
      api_key_last4: "1234",
      updated_at: new Date().toISOString(),
    };
    fetchMock
      .mockResolvedValueOnce(jsonResponse(SETTINGS_NO_KEY))
      .mockResolvedValueOnce(jsonResponse(updated));

    renderWithProviders(<SettingsPage />);

    await waitFor(() => {
      expect(screen.getByRole("combobox", { name: /Provider/i })).toBeInTheDocument();
    });

    const select = screen.getByRole("combobox", { name: /Provider/i });
    await userEvent.selectOptions(select, "claude");
    await userEvent.type(screen.getByLabelText(/API key/i), "sk-ant-secret-1234");
    await userEvent.click(screen.getByRole("button", { name: /^Save$/i }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent("Settings saved.");
    });

    const patchCall = fetchMock.mock.calls.find(
      (call) => (call[1] as RequestInit | undefined)?.method === "PATCH",
    );
    expect(patchCall).toBeDefined();
    const body = JSON.parse((patchCall![1] as RequestInit).body as string);
    expect(body.news_ai_provider).toBe("claude");
    expect(body.api_key).toBe("sk-ant-secret-1234");

    expect(screen.getByLabelText(/API key/i)).toHaveValue("");
  });

  it("disables the form when news_ai_enabled is false", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ ...SETTINGS_NO_KEY, news_ai_enabled: false, effective_provider: "none" }),
    );

    renderWithProviders(<SettingsPage />);

    expect(await screen.findByText("Disabled")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: /Provider/i })).toBeDisabled();
    expect(screen.getByLabelText(/API key/i)).toBeDisabled();
    expect(screen.getByRole("button", { name: /^Save$/i })).toBeDisabled();
    // Toggle button shows the inverse action.
    expect(screen.getByRole("button", { name: /Enable/i })).toBeEnabled();
  });

  it("toggles enabled=false via the Disable button", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse(SETTINGS_NO_KEY))
      .mockResolvedValueOnce(
        jsonResponse({ ...SETTINGS_NO_KEY, news_ai_enabled: false, effective_provider: "none" }),
      );

    renderWithProviders(<SettingsPage />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Disable/i })).toBeInTheDocument();
    });
    await userEvent.click(screen.getByRole("button", { name: /Disable/i }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/disabled/i);
    });
    const patchCall = fetchMock.mock.calls.find(
      (call) => (call[1] as RequestInit | undefined)?.method === "PATCH",
    );
    expect(patchCall).toBeDefined();
    const body = JSON.parse((patchCall![1] as RequestInit).body as string);
    expect(body.news_ai_enabled).toBe(false);
  });

  it("shows the last4 indicator when a key is already configured", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        ...SETTINGS_NO_KEY,
        news_ai_provider: "openai",
        effective_provider: "openai",
        api_key_configured: true,
        api_key_last4: "wxyz",
      }),
    );

    renderWithProviders(<SettingsPage />);

    expect(await screen.findByText(/Configured · ends in …wxyz/i)).toBeInTheDocument();
    // Provider name is humanized in the summary block. Scope to the <dd> since
    // the dropdown also has an "OpenAI" option.
    expect(screen.getByText("OpenAI", { selector: "dd" })).toBeInTheDocument();
  });

  it("renders 'Using server default (...)' when the user has no override", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ ...SETTINGS_NO_KEY, news_ai_provider: null, effective_provider: "claude" }),
    );

    renderWithProviders(<SettingsPage />);

    expect(
      await screen.findByText(/Using server default \(Anthropic Claude\)/i),
    ).toBeInTheDocument();
  });

  it("submits vLLM provider with base URL and free-text model", async () => {
    const updated = {
      ...SETTINGS_NO_KEY,
      news_ai_provider: "vllm",
      news_ai_base_url: "http://localhost:8000/v1",
      news_ai_model: "my-local-model",
      effective_provider: "vllm",
      effective_model: "my-local-model",
      updated_at: new Date().toISOString(),
    };
    fetchMock
      .mockResolvedValueOnce(jsonResponse(SETTINGS_NO_KEY))
      .mockResolvedValueOnce(jsonResponse(updated));

    renderWithProviders(<SettingsPage />);

    await waitFor(() => {
      expect(screen.getByRole("combobox", { name: /Provider/i })).toBeInTheDocument();
    });

    await userEvent.selectOptions(screen.getByRole("combobox", { name: /Provider/i }), "vllm");
    await userEvent.type(screen.getByLabelText(/Base URL/i), "http://localhost:8000/v1");
    await userEvent.type(screen.getByLabelText(/^Model$/i), "my-local-model");
    await userEvent.click(screen.getByRole("button", { name: /^Save$/i }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent("Settings saved.");
    });

    const patchCall = fetchMock.mock.calls.find(
      (call) => (call[1] as RequestInit | undefined)?.method === "PATCH",
    );
    expect(patchCall).toBeDefined();
    const body = JSON.parse((patchCall![1] as RequestInit).body as string);
    expect(body.news_ai_provider).toBe("vllm");
    expect(body.news_ai_base_url).toBe("http://localhost:8000/v1");
    expect(body.news_ai_model).toBe("my-local-model");
  });

  it("surfaces the server's validation error when the key is rejected", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse(SETTINGS_NO_KEY))
      .mockResolvedValueOnce(
        jsonResponse({ detail: "Anthropic rejected the API key (401)." }, 400),
      );

    renderWithProviders(<SettingsPage />);

    await waitFor(() => {
      expect(screen.getByRole("combobox", { name: /Provider/i })).toBeInTheDocument();
    });
    await userEvent.selectOptions(screen.getByRole("combobox", { name: /Provider/i }), "claude");
    await userEvent.type(screen.getByLabelText(/API key/i), "sk-bad");
    await userEvent.click(screen.getByRole("button", { name: /^Save$/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/rejected the API key/i);
    // Status confirmation should NOT appear on failure.
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
