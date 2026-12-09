"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiClientError, apiFetch } from "@/lib/api/client";
import type { KbStatus, KnowledgeBaseFile } from "@/lib/api/types";

const ALLOWED_EXTENSIONS = [".pdf", ".txt"]; // backend KnowledgeBaseService.extensionOf
const MAX_FILE_BYTES = 5 * 1024 * 1024; // backend app.knowledge-base.max-file-bytes
const MAX_FILES = 5; // backend KnowledgeBaseService.MAX_CONVERSATION_FILES
const POLL_MS = 2000;

const STATUS_BADGE: Record<KbStatus, string> = {
  processing: "badge badge-warn",
  ready: "badge badge-accent",
  failed: "badge badge-danger",
};

/**
 * K3: files the user attaches to THIS conversation (POST/GET/DELETE /conversations/{id}/files). Only this chat
 * can retrieve them; the agent's creator never sees them. Processing runs in the background, so the list is
 * polled while a file is still "processing".
 */
export function ChatAttachments({ conversationId, token }: { conversationId: string; token: string }) {
  const [files, setFiles] = useState<KnowledgeBaseFile[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      setFiles(await apiFetch<KnowledgeBaseFile[]>(`/conversations/${conversationId}/files`, { token }));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.apiError.message : "Could not load attached files.");
    }
  }, [conversationId, token]);

  useEffect(() => {
    // Fetch-on-mount: load() sets state only after the request resolves (same as the polling below).
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, [load]);

  const hasProcessing = files?.some((f) => f.status === "processing") ?? false;
  useEffect(() => {
    if (!hasProcessing) return;
    const id = setInterval(load, POLL_MS);
    return () => clearInterval(id);
  }, [hasProcessing, load]);

  async function handlePick(e: React.ChangeEvent<HTMLInputElement>) {
    setError(null);
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (!ALLOWED_EXTENSIONS.some((ext) => file.name.toLowerCase().endsWith(ext))) {
      setError("Only .pdf and .txt files are supported.");
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setError("File is larger than 5 MB.");
      return;
    }
    const form = new FormData();
    form.append("file", file);
    setBusy(true);
    try {
      const kb = await apiFetch<KnowledgeBaseFile>(`/conversations/${conversationId}/files`, {
        method: "POST",
        token,
        body: form,
      });
      setFiles((prev) => [kb, ...(prev ?? [])]);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.apiError.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(f: KnowledgeBaseFile) {
    if (!window.confirm(`Remove ${f.file_name} from this chat?`)) return;
    setBusy(true);
    setError(null);
    try {
      await apiFetch<void>(`/conversations/${conversationId}/files/${f.id}`, { method: "DELETE", token });
      setFiles((prev) => (prev ?? []).filter((x) => x.id !== f.id));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.apiError.message : "Delete failed.");
      load();
    } finally {
      setBusy(false);
    }
  }

  const full = (files?.length ?? 0) >= MAX_FILES;

  return (
    <div className="stack-sm" style={{ fontSize: "var(--t-2)" }}>
      <div className="row" style={{ gap: 8 }}>
        <span style={{ fontWeight: 500 }}>Attached files</span>
        <span className="badge">{files ? `${files.length}/${MAX_FILES}` : "-"}</span>
        <span className="spacer" />
        <input
          ref={inputRef}
          type="file"
          accept={ALLOWED_EXTENSIONS.join(",")}
          style={{ display: "none" }}
          onChange={handlePick}
        />
        <button
          type="button"
          className="btn btn-sm"
          disabled={busy || full || files === null}
          title={full ? `At most ${MAX_FILES} files per chat` : "Attach a .pdf or .txt file (max 5 MB) to this chat"}
          onClick={() => inputRef.current?.click()}
        >
          {busy ? "Working..." : "Attach file"}
        </button>
      </div>
      <p className="faint" style={{ margin: 0, fontSize: "var(--t-1)" }}>
        Only this chat can use these files; the agent&apos;s creator cannot see them.
      </p>
      {error && <p style={{ margin: 0, color: "var(--danger)" }}>{error}</p>}
      {files && files.length > 0 && (
        <div className="stack-sm">
          {files.map((f) => (
            <div key={f.id} className="row" style={{ gap: 8 }}>
              <span className="mono" style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {f.file_name}
              </span>
              <span className={STATUS_BADGE[f.status]}>{f.status}</span>
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                disabled={busy || f.status === "processing"}
                title={f.status === "processing" ? "Wait until the file is ready or failed" : "Remove this file"}
                onClick={() => handleDelete(f)}
              >
                Remove
              </button>
            </div>
          ))}
          {files.some((f) => f.status === "failed") && (
            <p className="faint" style={{ margin: 0, fontSize: "var(--t-1)" }}>
              Failed: no extractable text, more than 200 chunks, or the RAG service was unavailable.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
