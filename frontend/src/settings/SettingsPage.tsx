import { useEffect, useState, type FormEvent } from "react";

import { useLocation } from "react-router-dom";

import { AccountSection } from "./AccountSection";
import { ApiTokensSection } from "./ApiTokensSection";
import { CapacitySection } from "./CapacitySection";
import { SprintLengthSection } from "./SprintLengthSection";
import { useProviderModels, useUpdateUserSettings, useUserSettings } from "./queries";
import type { CatalogProvider, ProviderChoice, ProviderModels, UserSettingsUpdate } from "./types";

const PROVIDER_OPTIONS: { value: "" | ProviderChoice; label: string; hint: string }[] = [
  { value: "", label: "Server default", hint: "Whatever the server is set to" },
  { value: "claude", label: "Anthropic Claude", hint: "Uses your own key" },
  { value: "openai", label: "OpenAI", hint: "Uses your own key" },
  { value: "vllm", label: "vLLM", hint: "Your own server" },
];

const SECTIONS = [
  { id: "ai", label: "AI drafting" },
  { id: "capacity", label: "Capacity" },
  { id: "sprints", label: "Sprints" },
  { id: "tokens", label: "API tokens" },
  { id: "account", label: "Account" },
] as const;

function formatSavedAt(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function SettingsNav() {
  const { hash } = useLocation();
  const current = hash.replace("#", "") || "ai";
  return (
    <nav className="settings-nav" aria-label="Settings sections">
      {SECTIONS.map((s) => (
        <a
          key={s.id}
          href={`#${s.id}`}
          className={current === s.id ? "is-active" : undefined}
          aria-current={current === s.id ? "location" : undefined}
        >
          {s.label}
        </a>
      ))}
    </nav>
  );
}

const PROVIDER_LABEL: Record<ProviderChoice, string> = {
  claude: "Anthropic Claude",
  openai: "OpenAI",
  vllm: "vLLM (self-hosted)",
  none: "Disabled",
};

function toCatalogProvider(provider: "" | ProviderChoice): CatalogProvider | null {
  return provider === "claude" || provider === "openai" ? provider : null;
}

function describeModelList(models: ProviderModels | undefined): string | null {
  if (!models) return null;
  if (models.error) {
    const shown = models.source === "cache" ? "the last list loaded" : "the built-in list";
    const reason = models.error.replace(/\.$/, "");
    return `Couldn't load the current model list: ${reason}. Showing ${shown}.`;
  }
  if (models.source === "fallback") {
    return "Showing the built-in list. Enter an API key to load the provider's current models.";
  }
  return null;
}

function describeKeyState(configured: boolean, last4: string | null): string {
  if (!configured) return "Not configured";
  return last4 ? `Configured · ends in …${last4}` : "Configured";
}

export function SettingsPage() {
  const settings = useUserSettings();
  const update = useUpdateUserSettings();

  const [provider, setProvider] = useState<"" | ProviderChoice>("");
  const [model, setModel] = useState<string>("");
  const [baseUrl, setBaseUrl] = useState<string>("");
  const [apiKey, setApiKey] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  // A saved model the provider no longer lists; shown once it's reset.
  const [droppedModel, setDroppedModel] = useState<string | null>(null);

  const catalogProvider = toCatalogProvider(provider);
  const providerModels = useProviderModels(catalogProvider, apiKey);
  // Only a list the provider actually returned can rule a model out; the
  // built-in fallback may lag behind what the key can use.
  const listedModels =
    providerModels.query.data && providerModels.query.data.source !== "fallback"
      ? providerModels.query.data.models
      : null;

  useEffect(() => {
    if (settings.data) {
      setProvider(
        settings.data.news_ai_provider === "none" ? "" : (settings.data.news_ai_provider ?? ""),
      );
      setModel(settings.data.news_ai_model ?? "");
      setBaseUrl(settings.data.news_ai_base_url ?? "");
    }
  }, [settings.data]);

  useEffect(() => {
    if (listedModels && model && !listedModels.includes(model)) {
      setDroppedModel(model);
      setModel("");
    }
  }, [listedModels, model]);

  if (settings.isPending) {
    return <div className="loading">Loading settings…</div>;
  }
  if (settings.error) {
    return (
      <div className="error" role="alert">
        Failed to load settings: {settings.error.detail ?? settings.error.message}
      </div>
    );
  }

  const data = settings.data;
  const enabled = data.news_ai_enabled;
  const savedProviderLabel: string =
    data.news_ai_provider === null
      ? `Using server default (${PROVIDER_LABEL[data.effective_provider]})`
      : PROVIDER_LABEL[data.news_ai_provider];
  // Models for the *currently-selected* provider in the form (which may
  // differ from the persisted provider while the user is editing): the
  // live list once loaded, the settings payload's list until then.
  const modelOptions: string[] =
    catalogProvider === null
      ? []
      : (providerModels.query.data?.models ?? data.available_models?.[catalogProvider] ?? []);
  const defaultModel: string | undefined =
    catalogProvider === null
      ? undefined
      : (providerModels.query.data?.default_model ??
        data.default_models?.[catalogProvider] ??
        modelOptions[0]);
  const modelListNote: string | null = providerModels.query.error
    ? `Couldn't load the current model list: ${providerModels.query.error.detail ?? providerModels.query.error.message}`
    : describeModelList(providerModels.query.data);
  const isLoadingModels = providerModels.query.isFetching || providerModels.refresh.isPending;
  const modelDisplay: string =
    data.effective_model ?? (data.effective_provider === "none" ? "—" : "default");

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setStatusMessage(null);
    const payload: UserSettingsUpdate = {
      news_ai_provider: provider === "" ? null : provider,
      news_ai_model: model === "" ? null : model,
      news_ai_base_url: baseUrl.trim() === "" ? null : baseUrl.trim(),
    };
    if (apiKey) payload.api_key = apiKey;
    update.mutate(payload, {
      onSuccess: () => {
        setApiKey("");
        setStatusMessage("Settings saved.");
      },
    });
  }

  function saveModelOnly() {
    setStatusMessage(null);
    // Sending only news_ai_model tells the backend to skip the
    // credential re-validation roundtrip. The stored key was already
    // authenticated when it was set; changing the model doesn't
    // re-authenticate.
    update.mutate(
      { news_ai_model: model === "" ? null : model },
      {
        onSuccess: () => setStatusMessage("Model saved."),
      },
    );
  }

  function clearKey() {
    setStatusMessage(null);
    update.mutate(
      { api_key: "" },
      {
        onSuccess: () => setStatusMessage("API key cleared."),
      },
    );
  }

  function toggleEnabled() {
    setStatusMessage(null);
    update.mutate(
      { news_ai_enabled: !enabled },
      {
        onSuccess: () => {
          setStatusMessage(enabled ? "AI disabled." : "AI enabled.");
        },
      },
    );
  }

  function pickProvider(next: "" | ProviderChoice) {
    setProvider(next);
    // Switching providers clears any stale model/base-URL selection so the
    // form doesn't carry over values scoped to the previous provider.
    setModel("");
    setBaseUrl("");
    setDroppedModel(null);
  }

  const needsKey = provider === "claude" || provider === "openai" || provider === "vllm";

  return (
    <div className="page">
      <header className="page-header">
        <div className="page-title">
          <h1>Settings</h1>
          <span className="page-subtitle">AI drafting, API tokens and your account</span>
        </div>
      </header>

      <div className="settings-layout">
        <SettingsNav />
        <div className="settings-content">
          <form
            id="ai"
            className="card settings-section"
            onSubmit={handleSubmit}
            aria-label="AI provider settings"
          >
            <div className="settings-section-head">
              <div className="settings-section-title">
                <h2>AI answer drafting</h2>
                <p>
                  Drafts the back of a flashcard when you press Draft in the Library. Turning it off
                  keeps your configuration.
                </p>
              </div>
              <button
                type="button"
                role="switch"
                className="switch"
                aria-checked={enabled}
                aria-label="AI answer drafting"
                onClick={toggleEnabled}
                disabled={update.isPending}
              >
                <span className="switch-knob" aria-hidden="true" />
              </button>
            </div>

            {enabled ? (
              <div className="settings-section-body">
                <dl className="settings-status" aria-label="Current configuration">
                  <div>
                    <dt>Provider</dt>
                    <dd>{savedProviderLabel}</dd>
                  </div>
                  <div>
                    <dt>Model</dt>
                    <dd>
                      <code>{modelDisplay}</code>
                    </dd>
                  </div>
                  <div>
                    <dt>API key</dt>
                    <dd>{describeKeyState(data.api_key_configured, data.api_key_last4)}</dd>
                  </div>
                  {data.updated_at ? (
                    <div>
                      <dt>Last saved</dt>
                      <dd>{formatSavedAt(data.updated_at)}</dd>
                    </div>
                  ) : null}
                </dl>

                <fieldset className="provider-options">
                  <legend>Provider</legend>
                  <div className="provider-grid">
                    {PROVIDER_OPTIONS.map((opt) => (
                      <label
                        key={opt.value || "default"}
                        className={
                          provider === opt.value ? "provider-option is-selected" : "provider-option"
                        }
                      >
                        <input
                          type="radio"
                          name="provider"
                          className="visually-hidden"
                          value={opt.value}
                          checked={provider === opt.value}
                          onChange={() => pickProvider(opt.value)}
                        />
                        <span className="provider-option-name">{opt.label}</span>
                        <span className="provider-option-hint">{opt.hint}</span>
                      </label>
                    ))}
                  </div>
                </fieldset>

                {provider === "vllm" ? (
                  <>
                    <label>
                      <span>Base URL</span>
                      <input
                        type="text"
                        value={baseUrl}
                        onChange={(e) => setBaseUrl(e.target.value)}
                        placeholder="http://localhost:8000/v1"
                        autoComplete="off"
                        spellCheck={false}
                      />
                    </label>
                    <label>
                      <span>Model</span>
                      <input
                        type="text"
                        value={model}
                        onChange={(e) => setModel(e.target.value)}
                        placeholder="the model name your server was started with"
                        autoComplete="off"
                        spellCheck={false}
                      />
                    </label>
                  </>
                ) : null}

                {modelOptions.length > 0 ? (
                  <div className="settings-field">
                    <label htmlFor="settings-model">Model</label>
                    <div className="settings-field-row">
                      <select
                        id="settings-model"
                        value={model}
                        onChange={(e) => {
                          setModel(e.target.value);
                          setDroppedModel(null);
                        }}
                      >
                        <option value="">Use provider default ({defaultModel})</option>
                        {modelOptions.map((m) => (
                          <option key={m} value={m}>
                            {m}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        className="secondary"
                        onClick={() => providerModels.refresh.mutate()}
                        disabled={isLoadingModels}
                        title="Ask the provider for its current models now."
                      >
                        Refresh list
                      </button>
                      <button
                        type="button"
                        className="secondary"
                        onClick={saveModelOnly}
                        disabled={update.isPending || model === (data.news_ai_model ?? "")}
                        title="Save the selected model without re-validating the API key."
                      >
                        {update.isPending ? "Saving…" : "Save model"}
                      </button>
                    </div>
                    {droppedModel ? (
                      <p className="settings-hint" role="note">
                        {droppedModel} isn&apos;t in this provider&apos;s current list, so the
                        selection was reset to the provider default.
                      </p>
                    ) : null}
                    {isLoadingModels ? (
                      <p className="settings-hint" aria-live="polite">
                        Loading models…
                      </p>
                    ) : modelListNote ? (
                      <p className="settings-hint" aria-live="polite">
                        {modelListNote}
                      </p>
                    ) : null}
                  </div>
                ) : null}

                {needsKey ? (
                  <div className="settings-field">
                    <label htmlFor="settings-api-key">API key</label>
                    <div className="settings-field-row">
                      <input
                        id="settings-api-key"
                        type="password"
                        value={apiKey}
                        onChange={(e) => setApiKey(e.target.value)}
                        placeholder={
                          data.api_key_configured
                            ? `Saved key${data.api_key_last4 ? ` ending in ${data.api_key_last4}` : ""} — type to replace`
                            : provider === "vllm"
                              ? "Optional — only if your server requires auth"
                              : "sk-…"
                        }
                        autoComplete="off"
                        spellCheck={false}
                      />
                      {data.api_key_configured ? (
                        <button
                          type="button"
                          className="danger"
                          onClick={clearKey}
                          disabled={update.isPending}
                        >
                          Remove key
                        </button>
                      ) : null}
                    </div>
                    <p className="settings-hint">
                      Stored encrypted. Only the last four characters are ever shown.
                    </p>
                  </div>
                ) : null}

                <div className="settings-actions">
                  <button type="submit" disabled={update.isPending}>
                    {update.isPending ? "Testing…" : "Save and test"}
                  </button>
                  <span className="settings-hint">
                    Saving makes one short test call to the provider. Nothing changes unless it
                    succeeds.
                  </span>
                </div>
              </div>
            ) : (
              <p className="settings-off">
                Off. The Draft button is hidden in the Library; your provider, model and key are
                kept for when you turn it back on.
              </p>
            )}

            {update.error ? (
              <div className="error settings-message" role="alert">
                {update.error.detail ?? update.error.message}
              </div>
            ) : null}
            {statusMessage ? (
              <div className="settings-message muted" role="status">
                {statusMessage}
              </div>
            ) : null}
          </form>

          <CapacitySection />
          <SprintLengthSection />
          <ApiTokensSection />
          <AccountSection />
        </div>
      </div>
    </div>
  );
}
