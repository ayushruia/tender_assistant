import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { ChatMessage } from "../types";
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

  return (
    <div className="tab-body">
      <div className="card chat-card">
        <div className="section-head">
          <div>
            <h2>Tender assistant</h2>
            <p className="muted small">Guides you through the bid documents, asks for missing inputs and drafts the pack.</p>
          </div>
        </div>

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
