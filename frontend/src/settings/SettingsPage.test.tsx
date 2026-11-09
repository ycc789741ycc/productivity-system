import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../test/utils";
import { SettingsPage } from "./SettingsPage";
import type { ProviderModels, ProviderModelsRequest } from "./types";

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

const SETTINGS_URL = "/api/v1/user/settings";
const MODELS_URL = "/api/v1/user/settings/models";

const FALLBACK_MODELS = {
  claude: ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"],
  openai: ["gpt-6-luna", "gpt-6.1-terra", "gpt-6.1-sol", "gpt-6-astra"],
};

const DEFAULT_MODELS = { claude: "claude-haiku-5-5", openai: "gpt-6-luna" };

const SETTINGS_NO_KEY = {
  news_ai_enabled: true,
  news_ai_provider: null,
  news_ai_model: null,
  news_ai_base_url: null,
  effective_provider: "none",
  effective_model: null,
  api_key_configured: false,
  api_key_last4: null,
  available_models: FALLBACK_MODELS,
  default_models: DEFAULT_MODELS,
  updated_at: null,
};

function fallbackModels(request: ProviderModelsRequest): ProviderModels {
  return {
    provider: request.provider,
    models: FALLBACK_MODELS[request.provider],
    default_model: DEFAULT_MODELS[request.provider],
    source: "fallback",
    error: null,
  };
}

interface ApiMocks {
  settings: unknown;
  patch?: { body: unknown; status?: number };
  models?: (request: ProviderModelsRequest) => ProviderModels;
}

/** Route mocked fetch calls by URL + method, so call order doesn't matter. */
function mockApi({ settings, patch, models = fallbackModels }: ApiMocks) {
  fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url === SETTINGS_URL && method === "GET") return jsonResponse(settings);
    if (url === SETTINGS_URL && method === "PATCH") {
      return jsonResponse(patch?.body ?? settings, patch?.status ?? 200);
    }
    // The API tokens section on the same page; covered by its own tests.
    if (url === "/api/v1/api-tokens" && method === "GET") return jsonResponse({ items: [] });
    if (url === MODELS_URL && method === "POST") {
      return jsonResponse(models(JSON.parse(init?.body as string) as ProviderModelsRequest));
    }
    throw new Error(`unexpected request: ${method} ${url}`);
  });
}

function getCalls(url: string, method: string): RequestInit[] {
  return fetchMock.mock.calls
    .filter(
      ([u, init]) => u === url && ((init as RequestInit | undefined)?.method ?? "GET") === method,
    )
    .map(([, init]) => init as RequestInit);
}

function getModelRequests(): ProviderModelsRequest[] {
  return getCalls(MODELS_URL, "POST").map(
    (init) => JSON.parse(init.body as string) as ProviderModelsRequest,
  );
}

async function findProviderSelect() {
  return screen.findByRole("combobox", { name: /Provider/i });
}

describe("SettingsPage", () => {
  it("renders current settings and shows 'Not configured' for the key", async () => {
    mockApi({ settings: SETTINGS_NO_KEY });

    renderWithProviders(<SettingsPage />);

    expect(await screen.findByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
    expect(await screen.findByText("Not configured")).toBeInTheDocument();
  });

  it("submits provider + key and clears the key field on success", async () => {
    mockApi({
      settings: SETTINGS_NO_KEY,
      patch: {
        body: {
          ...SETTINGS_NO_KEY,
          news_ai_provider: "claude",
          effective_provider: "claude",
          api_key_configured: true,
          api_key_last4: "1234",
          updated_at: new Date().toISOString(),
        },
      },
    });

    renderWithProviders(<SettingsPage />);

    await userEvent.selectOptions(await findProviderSelect(), "claude");
    await userEvent.type(screen.getByLabelText(/API key/i), "sk-ant-secret-1234");
    await userEvent.click(screen.getByRole("button", { name: /^Save$/i }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent("Settings saved.");
    });

    const [patchCall] = getCalls(SETTINGS_URL, "PATCH");
    expect(patchCall).toBeDefined();
    const body = JSON.parse(patchCall!.body as string);
    expect(body.news_ai_provider).toBe("claude");
    expect(body.api_key).toBe("sk-ant-secret-1234");

    expect(screen.getByLabelText(/API key/i)).toHaveValue("");
  });

  it("disables the form when news_ai_enabled is false", async () => {
    mockApi({ settings: { ...SETTINGS_NO_KEY, news_ai_enabled: false } });

    renderWithProviders(<SettingsPage />);

    expect(await screen.findByText("Disabled")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: /Provider/i })).toBeDisabled();
    expect(screen.getByLabelText(/API key/i)).toBeDisabled();
    expect(screen.getByRole("button", { name: /^Save$/i })).toBeDisabled();
    // Toggle button shows the inverse action.
    expect(screen.getByRole("button", { name: /Enable/i })).toBeEnabled();
  });

  it("toggles enabled=false via the Disable button", async () => {
    mockApi({
      settings: SETTINGS_NO_KEY,
      patch: { body: { ...SETTINGS_NO_KEY, news_ai_enabled: false } },
    });

    renderWithProviders(<SettingsPage />);

    await userEvent.click(await screen.findByRole("button", { name: /Disable/i }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/disabled/i);
    });
    const [patchCall] = getCalls(SETTINGS_URL, "PATCH");
    expect(patchCall).toBeDefined();
    expect(JSON.parse(patchCall!.body as string).news_ai_enabled).toBe(false);
  });

  it("shows the last4 indicator when a key is already configured", async () => {
    mockApi({
      settings: {
        ...SETTINGS_NO_KEY,
        news_ai_provider: "openai",
        effective_provider: "openai",
        api_key_configured: true,
        api_key_last4: "wxyz",
      },
    });

    renderWithProviders(<SettingsPage />);

    expect(await screen.findByText(/Configured · ends in …wxyz/i)).toBeInTheDocument();
    // Provider name is humanized in the summary block. Scope to the <dd> since
    // the dropdown also has an "OpenAI" option.
    expect(screen.getByText("OpenAI", { selector: "dd" })).toBeInTheDocument();
  });

  it("renders 'Using server default (...)' when the user has no override", async () => {
    mockApi({ settings: { ...SETTINGS_NO_KEY, effective_provider: "claude" } });

    renderWithProviders(<SettingsPage />);

    expect(
      await screen.findByText(/Using server default \(Anthropic Claude\)/i),
    ).toBeInTheDocument();
  });

  it("submits vLLM provider with base URL and free-text model", async () => {
    mockApi({
      settings: SETTINGS_NO_KEY,
      patch: {
        body: {
          ...SETTINGS_NO_KEY,
          news_ai_provider: "vllm",
          news_ai_base_url: "http://localhost:8000/v1",
          news_ai_model: "my-local-model",
          effective_provider: "vllm",
          effective_model: "my-local-model",
          updated_at: new Date().toISOString(),
        },
      },
    });

    renderWithProviders(<SettingsPage />);

    await userEvent.selectOptions(await findProviderSelect(), "vllm");
    await userEvent.type(screen.getByLabelText(/Base URL/i), "http://localhost:8000/v1");
    await userEvent.type(screen.getByLabelText(/^Model$/i), "my-local-model");
    await userEvent.click(screen.getByRole("button", { name: /^Save$/i }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent("Settings saved.");
    });

    const [patchCall] = getCalls(SETTINGS_URL, "PATCH");
    const body = JSON.parse(patchCall!.body as string);
    expect(body.news_ai_provider).toBe("vllm");
    expect(body.news_ai_base_url).toBe("http://localhost:8000/v1");
    expect(body.news_ai_model).toBe("my-local-model");
    // vLLM has no catalog to list.
    expect(getModelRequests()).toEqual([]);
  });

  it("surfaces the server's validation error when the key is rejected", async () => {
    mockApi({
      settings: SETTINGS_NO_KEY,
      patch: { body: { detail: "Anthropic rejected the API key (401)." }, status: 400 },
    });

    renderWithProviders(<SettingsPage />);

    await userEvent.selectOptions(await findProviderSelect(), "claude");
    await userEvent.type(screen.getByLabelText(/API key/i), "sk-bad");
    await userEvent.click(screen.getByRole("button", { name: /^Save$/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/rejected the API key/i);
    // Status confirmation should NOT appear on failure.
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("lists the live models for a freshly typed key without saving", async () => {
    mockApi({
      settings: SETTINGS_NO_KEY,
      models: (request) =>
        request.api_key
          ? {
              provider: "openai",
              models: ["gpt-6-luna", "gpt-7-preview"],
              default_model: "gpt-6-luna",
              source: "live",
              error: null,
            }
          : fallbackModels(request),
    });

    renderWithProviders(<SettingsPage />);

    await userEvent.selectOptions(await findProviderSelect(), "openai");
    await userEvent.type(screen.getByLabelText(/API key/i), "sk-fresh-key");

    expect(await screen.findByRole("option", { name: "gpt-7-preview" })).toBeInTheDocument();
    expect(getModelRequests()).toContainEqual({ provider: "openai", api_key: "sk-fresh-key" });
    // The typed key is only ever sent once typing stops, never per keystroke.
    expect(getModelRequests().filter((r) => r.api_key && r.api_key !== "sk-fresh-key")).toEqual([]);
    expect(getCalls(SETTINGS_URL, "PATCH")).toEqual([]);
  });

  it("labels the default option with the provider's default model", async () => {
    mockApi({
      settings: { ...SETTINGS_NO_KEY, news_ai_provider: "openai", effective_provider: "openai" },
      models: () => ({
        provider: "openai",
        models: ["gpt-6-astra", "gpt-6-luna"],
        default_model: "gpt-6-luna",
        source: "cache",
        error: null,
      }),
    });

    renderWithProviders(<SettingsPage />);

    expect(
      await screen.findByRole("option", { name: "Use provider default (gpt-6-luna)" }),
    ).toBeInTheDocument();
  });

  it("resets a saved model the provider no longer lists", async () => {
    mockApi({
      settings: {
        ...SETTINGS_NO_KEY,
        news_ai_provider: "openai",
        news_ai_model: "gpt-4-turbo",
        effective_provider: "openai",
        effective_model: "gpt-4-turbo",
      },
      models: () => ({
        provider: "openai",
        models: ["gpt-6-luna", "gpt-6-astra"],
        default_model: "gpt-6-luna",
        source: "live",
        error: null,
      }),
    });

    renderWithProviders(<SettingsPage />);

    expect(
      await screen.findByText(/gpt-4-turbo isn't in this provider's current list/i),
    ).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: /^Model$/i })).toHaveValue("");
  });

  it("explains why the live list couldn't load", async () => {
    mockApi({
      settings: SETTINGS_NO_KEY,
      models: (request) => ({
        ...fallbackModels(request),
        error: request.api_key ? "OpenAI rejected the API key (401)." : null,
      }),
    });

    renderWithProviders(<SettingsPage />);

    await userEvent.selectOptions(await findProviderSelect(), "openai");
    expect(await screen.findByText(/Enter an API key to load/i)).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText(/API key/i), "sk-typo");
    expect(
      await screen.findByText(
        /model list: OpenAI rejected the API key \(401\)\. Showing the built-in list/i,
      ),
    ).toBeInTheDocument();
  });

  it("refreshes the list on request", async () => {
    mockApi({
      settings: { ...SETTINGS_NO_KEY, news_ai_provider: "claude", effective_provider: "claude" },
      models: (request) =>
        request.is_refresh
          ? {
              provider: "claude",
              models: ["claude-haiku-5-5", "claude-just-released"],
              default_model: "claude-haiku-5-5",
              source: "live",
              error: null,
            }
          : fallbackModels(request),
    });

    renderWithProviders(<SettingsPage />);

    await userEvent.click(await screen.findByRole("button", { name: /Refresh list/i }));

    expect(await screen.findByRole("option", { name: "claude-just-released" })).toBeInTheDocument();
    expect(getModelRequests()).toContainEqual({ provider: "claude", is_refresh: true });
  });
});
