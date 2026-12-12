"use client";

import { use, useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { AgentMemories } from "@/components/agent-memories";
import { ChatAttachments } from "@/components/chat-attachments";
import { ChatMarkdown } from "@/components/chat-markdown";
import { useAuth } from "@/context/auth-context";
import { API_BASE_URL, ApiClientError, apiFetch } from "@/lib/api/client";
import type {
  ChatMessage,
  ChatSourcesEvent,
  Conversation,
  ConversationListResponse,
  MessageListResponse,
  MessageSuggestions,
  RagSource,
} from "@/lib/api/types";

// "policy.txt (chunks 2, 5); your file notes.txt (chunk 0)": which documents the answer was grounded on.
// K3: files the user attached to this chat (origin "conversation") are labelled "your file".
function formatSources(sources: RagSource[]): string {
  const byFile = new Map<string, number[]>();
  for (const s of sources) {
    const key = `${s.origin === "conversation" ? "your file " : ""}${s.source_file}`;
    byFile.set(key, [...(byFile.get(key) ?? []), s.chunk_index ?? 0]);
  }
  return [...byFile.entries()]
    .map(([file, idx]) => `${file} (chunk${idx.length > 1 ? "s" : ""} ${idx.join(", ")})`)
    .join("; ");
}

// UNKNOWN: the passages were sent to the model but it did not say whether they support the answer.
function sourcesLabel(status: ChatMessage["answer_status"]): string {
  if (status === "PARTIAL") return "Partly answered from";
  if (status === "UNKNOWN") return "Retrieved (answer not verified)";
  return "Sources";
}

// H5: links cited by a web search, shown with their domain.
function WebSources({ sources }: { sources: RagSource[] }) {
  return (
    <div style={{ fontSize: "var(--t-1)", marginTop: 6 }}>
      <span className="badge badge-info">Web</span>
      <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
        {sources.map((s) => (
          <li key={s.url}>
            <a href={s.url} target="_blank" rel="noopener noreferrer" style={{ textDecoration: "underline" }}>
              {s.source_file}
            </a>{" "}
            <span className="faint mono">{new URL(s.url!).hostname}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

// H5: NotebookLM-style chips under a "not in my documents" answer.
function Suggestions({
  suggestions,
  onPick,
}: {
  suggestions: MessageSuggestions;
  onPick: (content: string, webSearch: boolean) => void;
}) {
  const web = suggestions.web_search_query;
  const chip = { textAlign: "left", whiteSpace: "normal", borderRadius: 999 } as const;
  return (
    <div className="stack-sm" style={{ alignSelf: "flex-start", alignItems: "flex-start", maxWidth: "80%" }}>
      {web && <span className="faint">Bạn muốn mình tìm trên web không? Bấm nút dưới đây hoặc trả lời &quot;ok&quot;.</span>}
      {web && (
        <button type="button" className="btn btn-sm" style={chip} onClick={() => onPick(`Tìm trên web: ${web}`, true)}>
          🔍 Tìm trên web: {web}
        </button>
      )}
      {suggestions.questions.map((q) => (
        <button key={q} type="button" className="btn btn-sm" style={chip} onClick={() => onPick(q, false)}>
          {q}
        </button>
      ))}
    </div>
  );
}

interface ChatPageProps {
  params: Promise<{ id: string }>;
}

// EventSource can't send an Authorization header, so the SSE response from
// POST /conversations/{id}/messages is read manually via fetch + a
// ReadableStream, parsing the "event: X\ndata: Y\n\n" frames ourselves.
async function streamChat(
  conversationId: string,
  content: string,
  webSearch: boolean,
  token: string,
  onChunk: (delta: string) => void,
  onSources: (event: ChatSourcesEvent) => void,
  onDone: (message: ChatMessage) => void,
  onError: (message: string) => void,
) {
  const res = await fetch(`${API_BASE_URL}/conversations/${conversationId}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify(webSearch ? { content, web_search: true } : { content }),
  });

  if (!res.ok || !res.body) {
    const body = await res.json().catch(() => null);
    onError(body?.message ?? `Request failed (${res.status})`);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sepIndex;
    while ((sepIndex = buffer.indexOf("\n\n")) !== -1) {
      const frame = buffer.slice(0, sepIndex);
      buffer = buffer.slice(sepIndex + 2);

      const eventLine = frame.split("\n").find((l) => l.startsWith("event:"));
      const dataLine = frame.split("\n").find((l) => l.startsWith("data:"));
      if (!eventLine || !dataLine) continue;

      const eventName = eventLine.slice("event:".length).trim();
      const data = JSON.parse(dataLine.slice("data:".length).trim());

      if (eventName === "chunk") onChunk(data.delta ?? "");
      else if (eventName === "sources") onSources(data as ChatSourcesEvent);
      else if (eventName === "done") onDone(data.message as ChatMessage);
      else if (eventName === "error") onError(data.message ?? "Unknown error");
    }
  }
}

export default function AgentChatPage({ params }: ChatPageProps) {
  const { id: agentId } = use(params);
  const { accessToken } = useAuth();
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [loading, setLoading] = useState(true);
  // Bumped after each answer so the memory panel looks for newly saved memories.
  const [memoryRefresh, setMemoryRefresh] = useState(0);
  const bottomRef = useRef<HTMLDivElement>(null);

  const setup = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    try {
      // Reuse an existing conversation for this agent if one exists, so
      // reopening the chat page doesn't spawn a new conversation every time.
      const mine = await apiFetch<ConversationListResponse>("/conversations", {
        token: accessToken,
        searchParams: { size: 100 },
      });
      let conv = mine.items.find((c) => c.agent_id === agentId) ?? null;

      if (!conv) {
        conv = await apiFetch<Conversation>("/conversations", {
          method: "POST",
          token: accessToken,
          body: { agent_id: agentId },
        });
      }
      setConversation(conv);

      const history = await apiFetch<MessageListResponse>(`/conversations/${conv.id}/messages`, {
        token: accessToken,
        searchParams: { size: 100 },
      });
      setMessages(history.items);
    } catch (err) {
      toast.error(
        err instanceof ApiClientError
          ? err.apiError.message
          : "Failed to start chat. Have you purchased this agent?",
      );
    } finally {
      setLoading(false);
    }
  }, [accessToken, agentId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setup();
  }, [setup]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  function handleSend(e: React.FormEvent) {
    e.preventDefault();
    if (!input.trim()) return;
    const content = input;
    setInput("");
    send(content, false);
  }

  async function send(content: string, webSearch: boolean) {
    if (!conversation || !accessToken || sending) return;

    const userMessage: ChatMessage = {
      id: `local-${Date.now()}`,
      conversation_id: conversation.id,
      role: "user",
      content,
      credit_charged: null,
      model_used: null,
      latency_ms: null,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMessage]);
    setSending(true);

    // SSE "sources" ({sources, grounded}) arrives right before "done": keep it and attach it to the answer.
    let sources: ChatSourcesEvent | null = null;
    await streamChat(
      conversation.id,
      content,
      webSearch,
      accessToken,
      () => {},
      (event) => {
        sources = event;
      },
      (message) => {
        const received: ChatSourcesEvent | null = sources;
        const withSources: ChatMessage = received
          ? {
              ...message,
              rag_sources: received.sources,
              grounded: received.grounded,
              answer_status: received.answer_status,
            }
          : message;
        setMessages((prev) => [...prev, withSources]);
        setMemoryRefresh((n) => n + 1);
        if (message.credit_charged) {
          toast.success(`-${message.credit_charged} credit`);
        }
        setSending(false);
      },
      (errorMessage) => {
        toast.error(errorMessage);
        setSending(false);
      },
    );
  }

  return (
    <div className="page" style={{ maxWidth: 720, display: "flex", flexDirection: "column", height: "calc(100vh - 100px)" }}>
      <div className="page-header">
        <div>
          <div className="page-eyebrow">
            <span className="accent">●</span> conduit://agents/{agentId.slice(0, 8)}/chat
          </div>
          <h1 className="page-title">Chat</h1>
        </div>
      </div>

      {conversation && accessToken && (
        <details className="card" style={{ padding: "10px 16px", marginBottom: 12 }}>
          <summary style={{ cursor: "pointer", fontSize: "var(--t-2)" }}>Files &amp; memory</summary>
          <div className="stack-md" style={{ marginTop: 12 }}>
            <ChatAttachments conversationId={conversation.id} token={accessToken} />
            <div className="divider" />
            <AgentMemories agentId={agentId} token={accessToken} refreshKey={memoryRefresh} />
          </div>
        </details>
      )}

      <div className="card" style={{ flex: 1, overflowY: "auto", padding: 16, display: "flex", flexDirection: "column", gap: 10 }}>
        {loading ? (
          <p className="faint">Loading...</p>
        ) : messages.length === 0 ? (
          <p className="faint">No messages yet. Say hello!</p>
        ) : (
          messages.map((m) => (
            <div
              key={m.id}
              style={{
                alignSelf: m.role === "user" ? "flex-end" : "flex-start",
                maxWidth: "80%",
                background: m.role === "user" ? "var(--accent)" : "var(--panel-2, var(--panel))",
                color: m.role === "user" ? "var(--bg)" : "var(--text)",
                borderRadius: 10,
                padding: "8px 12px",
              }}
            >
              {m.content == null ? (
                <span className="faint">(no response — provider error)</span>
              ) : m.role === "assistant" ? (
                <ChatMarkdown text={m.content} />
              ) : (
                <span style={{ whiteSpace: "pre-wrap" }}>{m.content}</span>
              )}
              {m.role === "assistant" && m.rag_sources && m.rag_sources.length > 0 && (
                m.rag_sources[0].origin === "web" ? (
                  <WebSources sources={m.rag_sources} />
                ) : (
                  <div className="faint mono" style={{ fontSize: "var(--t-1)", marginTop: 6 }}>
                    {sourcesLabel(m.answer_status)}: {formatSources(m.rag_sources)}
                  </div>
                )
              )}
              {m.credit_charged != null && (
                <div className="faint" style={{ fontSize: "var(--t-1)", marginTop: 4 }}>
                  -{m.credit_charged} credit
                </div>
              )}
            </div>
          ))
        )}
        {!sending && messages.at(-1)?.suggestions && (
          <Suggestions suggestions={messages.at(-1)!.suggestions!} onPick={send} />
        )}
        {sending && <p className="faint">Assistant is typing...</p>}
        <div ref={bottomRef} />
      </div>

      <form onSubmit={handleSend} className="row" style={{ gap: 10, marginTop: 12 }}>
        <input
          className="input"
          style={{ flex: 1 }}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Type a message..."
          disabled={sending || !conversation}
        />
        <button type="submit" className="btn btn-primary" disabled={sending || !conversation || !input.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}
