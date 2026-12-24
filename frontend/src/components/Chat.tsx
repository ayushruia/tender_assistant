import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { AIProvider, AISettings, ChatMessage } from "../types";
import { Markdown } from "../markdown";
import { Spinner } from "./ui";

const SUGGESTIONS = [
  "Which documents are still missing?",
  "Explain the EMD and MSE exemption for this bid",
  "Generate the submission pack",
  "What does the bid document say about eligibility?",
];

export function Chat({ tenderId }: { tenderId: number }) {
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [providers, setProviders] = useState<AIProvider[]>([]);
  const [aiSettings, setAiSettings] = useState<AISettings | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [draftProvider, setDraftProvider] = useState("guided");
  const [draftModel, setDraftModel] = useState("");
  const [draftKey, setDraftKey] = useState("");
  const [savingSettings, setSavingSettings] = useState(false);
  const [settingsError, setSettingsError] = useState("");
  const initialized = useRef(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (initialized.current) return;
    initialized.current = true;
    (async () => {
      try {
        const sessions = await api.chatSessions(tenderId);
        const session = sessions[0] ?? (await api.createChatSession(tenderId));
        setSessionId(session.id);
        setMessages(await api.chatMessages(session.id));
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setLoading(false);
      }
    })();
    api
      .aiProviders()
      .then(setProviders)
      .catch(() => undefined);
    api
      .aiSettings()
      .then((settings) => {
        setAiSettings(settings);
        setDraftProvider(settings.provider);
        setDraftModel(settings.model);
      })
      .catch(() => undefined);
  }, [tenderId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  const send = async (text: string) => {
    if (!text.trim() || !sessionId || sending) return;
    setInput("");
    setError("");
    setSending(true);
    setMessages((current) => [
      ...current,
      {
        id: -Date.now(),
        role: "user",
        content: text,
        meta: {},
        created_at: new Date().toISOString(),
      },
    ]);
    try {
      const reply = await api.sendChatMessage(sessionId, text);
      setMessages((current) => [...current, reply]);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSending(false);
    }
  };

  const openSettings = () => {
    setDraftProvider(aiSettings?.provider ?? "guided");
    setDraftModel(aiSettings?.model ?? "");
    setDraftKey("");
    setSettingsError("");
    setSettingsOpen((open) => !open);
  };

  const saveSettings = async () => {
    setSavingSettings(true);
    setSettingsError("");
    try {
      const updated = await api.saveAISettings({
        provider: draftProvider,
        model: draftModel,
        api_key: draftKey ? draftKey : undefined,
      });
      setAiSettings(updated);
      setDraftKey("");
      setSettingsOpen(false);
    } catch (err) {
      setSettingsError(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingSettings(false);
    }
  };

  const selectedProvider = providers.find((provider) => provider.id === draftProvider);
  const keySavedForDraft = aiSettings?.provider === draftProvider && aiSettings.has_key;
  const keylessDraft = Boolean(selectedProvider?.keyless);
  const keylessProviders = providers.filter((provider) => provider.keyless);
  const keyProviders = providers.filter((provider) => !provider.keyless);

  return (
    <div className="tab-body">
      <div className="card chat-card">
        <div className="section-head">
          <div>
            <h2>Tender assistant</h2>
            <p className="muted small">
              Guides you through the bid documents, asks for missing inputs, fills your profile and drafts the pack.
            </p>
          </div>
          <div className="row-actions">
            <span className={`badge badge-${aiSettings?.mode === "llm" ? "green" : "gray"}`}>
              {aiSettings
                ? aiSettings.mode === "llm"
                  ? `${aiSettings.label} · ${aiSettings.model}`
                  : "Guided mode · no AI key"
                : "Assistant"}
            </span>
            <button className="button small" onClick={openSettings}>
              AI settings
            </button>
          </div>
        </div>

        {settingsOpen && (
          <div className="ai-settings">
            <div className="ai-settings-row">
              <label className="field grow">
                <span className="field-label">Provider</span>
                <select
                  className="input"
                  value={draftProvider}
                  onChange={(event) => {
                    const id = event.target.value;
                    setDraftProvider(id);
                    const provider = providers.find((item) => item.id === id);
                    setDraftModel(provider?.models[0] ?? "");
                  }}
                >
                  <option value="guided">Guided mode (no AI)</option>
                  <optgroup label="Free · no API key needed">
                    {keylessProviders.map((provider) => (
                      <option key={provider.id} value={provider.id}>
                        {provider.label}
                        {provider.local ? " · local" : " · no key"}
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label="Free tier · API key">
                    {keyProviders.map((provider) => (
                      <option key={provider.id} value={provider.id}>
                        {provider.label}
                        {provider.configured ? "" : " · needs key"}
                      </option>
                    ))}
                  </optgroup>
                </select>
              </label>
              {draftProvider !== "guided" && (
                <label className="field grow">
                  <span className="field-label">Model</span>
                  <input
                    className="input"
                    list="chat-model-options"
                    value={draftModel}
                    placeholder="model id"
                    onChange={(event) => setDraftModel(event.target.value)}
                  />
                  <datalist id="chat-model-options">
                    {selectedProvider?.models.map((model) => (
                      <option key={model} value={model} />
                    ))}
                  </datalist>
                </label>
              )}
            </div>

            {draftProvider !== "guided" && (
              <label className="field">
                <span className="field-label">
                  {keylessDraft
                    ? "API key (optional - not required for this provider)"
                    : `API key ${keySavedForDraft ? "(saved - leave blank to keep)" : ""}`}
                </span>
                <input
                  className="input"
                  type="password"
                  autoComplete="off"
                  placeholder={
                    keySavedForDraft
                      ? "••••••••  enter a new key to replace"
                      : keylessDraft
                        ? "leave blank - no API key needed"
                        : "paste the provider's API key"
                  }
                  value={draftKey}
                  onChange={(event) => setDraftKey(event.target.value)}
                />
              </label>
            )}

            {selectedProvider?.note && <p className="hint">{selectedProvider.note}</p>}
            <p className="hint">
              No-key options: OVHcloud (DeepSeek V4.1 Flash, Qwen, Llama, Mistral), Kilo Gateway, GrexLabs,
              BlockRun, Pollinations, OpenCode Zen, AI Horde and Ollama locally. Key-based free tiers:
              OpenRouter, Groq, Gemini, Mistral, Cerebras, Together, Hugging Face and DeepSeek. Free public
              endpoints have rate limits - avoid sending confidential company data through them.
            </p>
            {settingsError && <div className="alert red">{settingsError}</div>}
            <div className="row-actions">
              <button className="button primary" onClick={saveSettings} disabled={savingSettings}>
                {savingSettings ? "Saving…" : "Use this assistant"}
              </button>
              <button className="button" onClick={() => setSettingsOpen(false)}>
                Cancel
              </button>
            </div>
          </div>
        )}

        <div className="chat-window">
          {loading ? (
            <Spinner label="Starting the assistant" />
          ) : (
            <div className="chat-messages">
              {messages.length === 0 && (
                <div className="chat-intro">
                  <div className="assistant-avatar">TD</div>
                  <div>
                    <strong>Hi, I'm your tender assistant.</strong>
                    <p className="muted">
                      Ask me about this bid, your missing documents or your company profile. I'll keep asking for
                      whatever is still needed.
                    </p>
                  </div>
                </div>
              )}
              {messages.map((message) => (
                <div key={message.id} className={`msg ${message.role}`}>
                  {message.role === "assistant" && <div className="assistant-avatar">TD</div>}
                  <div className="bubble">
                    <Markdown text={message.content} />
                    {message.role === "assistant" && Boolean(message.meta?.fallback) && (
                      <p className="chat-note">AI provider unavailable - answered in guided mode.</p>
                    )}
                  </div>
                </div>
              ))}
              {sending && (
                <div className="msg assistant">
                  <div className="assistant-avatar">TD</div>
                  <div className="bubble typing">
                    <span />
                    <span />
                    <span />
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          )}

          {error && <div className="alert red">{error}</div>}

          <div className="suggestions">
            {SUGGESTIONS.map((suggestion) => (
              <button key={suggestion} className="chip" onClick={() => send(suggestion)} disabled={sending || loading}>
                {suggestion}
              </button>
            ))}
          </div>

          <form
            className="chat-input"
            onSubmit={(event) => {
              event.preventDefault();
              send(input);
            }}
          >
            <input
              className="input grow"
              placeholder="Ask the assistant, or tell it what you need…"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              disabled={sending || loading}
            />
            <button className="button primary" disabled={sending || loading || !input.trim()}>
              Send
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
