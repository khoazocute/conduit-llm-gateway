"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiClientError, apiFetch } from "@/lib/api/client";
import type { UserMemory } from "@/lib/api/types";

/**
 * K2: "Agent nhớ gì về bạn" - long-term memories of the signed-in user with this agent
 * (GET/DELETE /agents/{id}/memories). Only the user sees their own memories. New memories are saved in the
 * background after a reply, so `refreshKey` (bumped by the chat page after each answer) reloads the list.
 */
export function AgentMemories({ agentId, token, refreshKey }: { agentId: string; token: string; refreshKey: number }) {
  const [memories, setMemories] = useState<UserMemory[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setMemories(await apiFetch<UserMemory[]>(`/agents/${agentId}/memories`, { token }));
      setError(null);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.apiError.message : "Could not load memories.");
    }
  }, [agentId, token]);

  useEffect(() => {
    // Fetch-on-mount and after each answer: load() sets state only after the request resolves.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, [load, refreshKey]);

  // Memory extraction runs after the reply is sent: look again shortly after each answer.
  useEffect(() => {
    if (refreshKey === 0) return;
    const id = setTimeout(load, 4000);
    return () => clearTimeout(id);
  }, [refreshKey, load]);

  async function remove(path: string, confirmText: string) {
    if (!window.confirm(confirmText)) return;
    setBusy(true);
    try {
      await apiFetch<void>(path, { method: "DELETE", token });
      await load();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.apiError.message : "Delete failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack-sm" style={{ fontSize: "var(--t-2)" }}>
      <div className="row" style={{ gap: 8 }}>
        <span style={{ fontWeight: 500 }}>What this agent remembers about you</span>
        <span className="badge">{memories ? memories.length : "-"}</span>
        <span className="spacer" />
        <button type="button" className="btn btn-sm btn-ghost" disabled={busy} onClick={load}>
          Refresh
        </button>
        <button
          type="button"
          className="btn btn-sm btn-danger"
          disabled={busy || !memories || memories.length === 0}
          onClick={() =>
            remove(`/agents/${agentId}/memories`, "Forget everything this agent remembers about you?")
          }
        >
          Forget all
        </button>
      </div>
      <p className="faint" style={{ margin: 0, fontSize: "var(--t-1)" }}>
        Saved from your chats when the agent has memory turned on. Only you can see them.
      </p>
      {error && <p style={{ margin: 0, color: "var(--danger)" }}>{error}</p>}
      {memories && memories.length === 0 && <p className="faint" style={{ margin: 0 }}>Nothing remembered yet.</p>}
      {memories && memories.length > 0 && (
        <div className="stack-sm">
          {memories.map((m) => (
            <div key={m.id} className="row" style={{ gap: 8, alignItems: "flex-start" }}>
              <span style={{ flex: 1 }}>{m.content}</span>
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                disabled={busy}
                title="Forget this"
                onClick={() => remove(`/agents/${agentId}/memories/${m.id}`, `Forget: "${m.content}"?`)}
              >
                Forget
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
