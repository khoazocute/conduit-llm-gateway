"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiClientError, apiFetch } from "@/lib/api/client";
import { DEFAULT_PIPELINE, PipelineEditor, cleanPipeline } from "@/components/pipeline-editor";
import {
  CHUNKING_METHODS,
  PIPELINE_STEPS,
  type ChunkingMethod,
  type ChunkingParams,
  type KbStatus,
  type KbType,
  type KnowledgeBaseFile,
  type RagConfig,
  type RagPipelineStep,
  type RagConfigResponse,
} from "@/lib/api/types";

const KB_LABELS: Record<KbType, string> = {
  vector: "Vector DB (pgvector)",
  graph: "Graph DB (Neo4j)",
  hybrid: "Hybrid (vector + graph)",
};

// Numbers: TASK-82, HotpotQA 200 multi-hop questions, share of questions where both needed passages are in the top 5.
const KB_HINTS: Record<KbType, string> = {
  vector:
    "Default and recommended: matches meaning, cheap to upload. In our test it found all needed passages for 91% of questions.",
  graph:
    "Finds passages that mention the entities named in the question (people, products, article numbers) and their neighbours. In our test it reached 29%: use it only when questions name entities explicitly.",
  hybrid:
    "Runs both and fuses the two rankings (RRF). It keeps the vector safety net and adds exact entity hits; in our test it scored 84%, not better than vector alone (91%).",
};

interface RagConfigFormProps {
  agentId: string;
  token: string | null;
}

/**
 * TASK-79: creator picks (a) vector or graph knowledge base, (b) chunking method, and toggles the
 * linear pipeline steps. Saved separately from the agent form via PUT /agents/{id}/rag-config,
 * allowed in any agent status. The pgvector index is system-wide and shown read-only.
 */
export function RagConfigForm({ agentId, token }: RagConfigFormProps) {
  const [loaded, setLoaded] = useState<RagConfigResponse | null>(null);
  const [kbType, setKbType] = useState<KbType>("vector");
  // Defaults for a new config: structure-500 won the end-to-end evaluation (TASK-83,
  // docs/experiment-results.md section 21); no overlap, 5000-char context budget (see DEFAULT_PIPELINE).
  const [method, setMethod] = useState<ChunkingMethod>("structure");
  const [chunkSize, setChunkSize] = useState("500");
  const [overlap, setOverlap] = useState("0");
  const [metadataPrefix, setMetadataPrefix] = useState(false);
  const [topK, setTopK] = useState("5");
  const [steps, setSteps] = useState<RagPipelineStep[]>(DEFAULT_PIPELINE);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  function applyConfig(cfg: RagConfig | null) {
    if (!cfg) return;
    setKbType(cfg.kb_type);
    setMethod(cfg.chunking.method);
    setChunkSize(String(cfg.chunking.params.chunk_size ?? ""));
    setOverlap(String(cfg.chunking.params.overlap ?? ""));
    setMetadataPrefix(cfg.chunking.params.metadata_prefix === true);
    setTopK(String(cfg.top_k));
    // Saved pipelines may lack newer modules (old 4-step configs): append them switched off, call_llm kept last.
    const known = new Set<string>(cfg.pipeline.map((s) => s.step));
    // web_search is the exception: the backend turns it on for saved configs that filter by relevance, so show the same.
    const filtering = cfg.pipeline.some((s) => s.step === "filter_relevance" && s.enabled);
    const missing = PIPELINE_STEPS.filter((name) => !known.has(name)).map((step) => ({
      step,
      enabled: step === "web_search" && filtering,
      params: {},
    }));
    const last = cfg.pipeline[cfg.pipeline.length - 1];
    const body = last?.step === "call_llm" ? cfg.pipeline.slice(0, -1) : cfg.pipeline;
    setSteps([...body, ...missing, ...(last?.step === "call_llm" ? [last] : [])]);
  }

  useEffect(() => {
    if (!token) return;
    apiFetch<RagConfigResponse>(`/agents/${agentId}/rag-config`, { token })
      .then((res) => {
        setLoaded(res);
        applyConfig(res.rag_config);
      })
      .catch(() => setMessage({ kind: "error", text: "Could not load RAG config." }));
  }, [agentId, token]);

  const usesOverlap = method !== "semantic";

  function errorText(err: unknown, fallback: string) {
    return err instanceof ApiClientError ? err.apiError.message : fallback;
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    const params: ChunkingParams = {};
    if (chunkSize !== "") params.chunk_size = Number(chunkSize);
    // Semantic chunking has no overlap (the backend rejects it).
    if (usesOverlap && overlap !== "") params.overlap = Number(overlap);
    // Graph knowledge bases do not embed chunks in pgvector (the backend rejects the option there).
    if (metadataPrefix && kbType !== "graph") params.metadata_prefix = true;
    try {
      const res = await apiFetch<RagConfigResponse>(`/agents/${agentId}/rag-config`, {
        method: "PUT",
        token,
        body: {
          kb_type: kbType,
          chunking: { method, params },
          top_k: Number(topK),
          pipeline: cleanPipeline(steps),
        },
      });
      setLoaded(res);
      applyConfig(res.rag_config);
      setMessage({ kind: "ok", text: "RAG config saved." });
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err, "Failed to save RAG config.") });
    } finally {
      setSaving(false);
    }
  }

  async function handleDisable() {
    setSaving(true);
    setMessage(null);
    try {
      await apiFetch<void>(`/agents/${agentId}/rag-config`, { method: "DELETE", token });
      setLoaded((prev) => (prev ? { ...prev, rag_config: null } : prev));
      setMessage({ kind: "ok", text: "RAG disabled for this agent." });
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err, "Failed to disable RAG.") });
    } finally {
      setSaving(false);
    }
  }

  const enabled = loaded?.rag_config != null;

  return (
    <>
    <form onSubmit={handleSave} className="card stack-md" style={{ marginTop: 24, maxWidth: 760 }}>
      <div className="row">
        <span className="mono faint">03</span>
        <span style={{ fontWeight: 500 }}>Knowledge base (RAG)</span>
        <span className="spacer" />
        <span className={`badge ${enabled ? "badge-accent" : ""}`}>{enabled ? "enabled" : "off"}</span>
      </div>
      <p className="faint" style={{ fontSize: "var(--t-2)", margin: 0 }}>
        Can be changed in any status. Documents already uploaded are NOT re-chunked or re-indexed
        automatically: after changing the chunking method or the knowledge base type, upload the
        documents again.
      </p>

      <div>
        <div className="label">Knowledge base type</div>
        <div className="seg">
          {(["vector", "graph", "hybrid"] as const).map((t) => (
            <button
              key={t}
              type="button"
              className={kbType === t ? "is-active" : ""}
              onClick={() => setKbType(t)}
            >
              {KB_LABELS[t]}
            </button>
          ))}
        </div>
        <div className="faint" style={{ fontSize: "var(--t-1)", marginTop: 6 }}>
          {KB_HINTS[kbType]} Use the retrieval test below to check on your own documents (see docs/rag-guide.md).
        </div>
        {kbType !== "vector" && (
          <div className="mono" style={{ fontSize: "var(--t-1)", marginTop: 6, color: "var(--warn)" }}>
            Uploading builds the graph with one gpt-4o-mini call per chunk (about 126x the cost of vector, slower, up to
            100 chunks per file; about 3% of short passages may yield no entities).
            {kbType === "hybrid" && " Hybrid also stores the vectors, so a failure on either side fails the file."}
          </div>
        )}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr 1fr 1fr", gap: 14 }}>
        <div>
          <div className="label">Chunking method</div>
          <select className="select" value={method} onChange={(e) => setMethod(e.target.value as ChunkingMethod)}>
            {CHUNKING_METHODS.map((m) => (
              <option key={m} value={m}>
                {m === "structure" ? "structure (recommended)" : m}
              </option>
            ))}
          </select>
        </div>
        <div>
          <div className="label">Chunk size</div>
          <input className="input" type="number" min={100} max={4000} value={chunkSize} onChange={(e) => setChunkSize(e.target.value)} />
        </div>
        <div>
          <div className="label">Overlap</div>
          <input
            className="input"
            type="number"
            min={0}
            value={usesOverlap ? overlap : ""}
            disabled={!usesOverlap}
            placeholder={usesOverlap ? "" : "n/a"}
            onChange={(e) => setOverlap(e.target.value)}
          />
        </div>
        <div>
          <div className="label">Top-k</div>
          <input className="input" type="number" min={1} max={20} value={topK} onChange={(e) => setTopK(e.target.value)} required />
          <div className="faint" style={{ fontSize: "var(--t-1)", marginTop: 4 }}>
            Not used while Retrieve has a context budget.
          </div>
        </div>
      </div>

      <label className="row" style={{ gap: 6, fontSize: "var(--t-1)" }}>
        <input
          type="checkbox"
          checked={metadataPrefix && kbType !== "graph"}
          disabled={kbType === "graph"}
          onChange={(e) => setMetadataPrefix(e.target.checked)}
        />
        <span>Add document title and headings to each chunk before embedding</span>
        <span className="faint">
          (e.g. &quot;Land Law &gt; Chapter II &gt; Article 12&quot;; the chunk text itself is unchanged; applies to files
          uploaded after saving, re-upload to change existing files; vector and hybrid only)
        </span>
      </label>

      {method === "auto" && (
        <div className="faint" style={{ fontSize: "var(--t-1)" }}>
          Auto: documents with at least 3 headings (Markdown #, Chapter/Article, numbered sections) covering most of
          the text are cut at their headings (structure); other documents are cut by size (fixed). The method used for
          each file is shown in the Documents list.
        </div>
      )}

      <div className="faint mono" style={{ fontSize: "var(--t-1)" }}>
        Index: <span className="dim">{loaded?.index_method ?? "-"}</span> (system-wide, chosen by the platform -
        pgvector indexes the whole embedding column, not one agent)
      </div>

      <div>
        <div className="label">Pipeline (runs in this order)</div>
        <p className="faint" style={{ fontSize: "var(--t-1)", margin: "0 0 6px" }}>
          Drag modules (or use the arrows) to change the order, add or remove optional modules, and set their
          parameters. The server rejects orders that make no sense (for example filtering before retrieving) and says
          which rule was broken.
        </p>
        <PipelineEditor steps={steps} onChange={setSteps} />
      </div>

      {message && (
        <p style={{ margin: 0, color: message.kind === "ok" ? "var(--accent)" : "var(--danger)" }}>{message.text}</p>
      )}

      <div className="row">
        <button type="submit" className="btn btn-primary" disabled={saving || !loaded}>
          {saving ? "Saving..." : "Save RAG config"}
        </button>
        {enabled && (
          <button type="button" className="btn btn-danger" disabled={saving} onClick={handleDisable}>
            Disable RAG
          </button>
        )}
      </div>
      {!enabled && loaded && (
        <p className="faint" style={{ fontSize: "var(--t-1)", margin: 0 }}>
          Save the RAG config to enable document upload: files are chunked with the saved settings.
        </p>
      )}
    </form>
    {enabled && <KnowledgeFiles agentId={agentId} token={token} />}
    {enabled && <RetrievalTest agentId={agentId} token={token} />}
    </>
  );
}

const MAX_FILE_BYTES = 5 * 1024 * 1024; // backend app.knowledge-base.max-file-bytes
const ALLOWED_EXTENSIONS = [".pdf", ".txt"]; // backend KnowledgeBaseService.extensionOf
const POLL_MS = 3000;

const STATUS_BADGE: Record<KbStatus, string> = {
  processing: "badge badge-warn",
  ready: "badge badge-accent",
  failed: "badge badge-danger",
};

/**
 * Upload documents into the agent's knowledge base (POST /agents/{id}/knowledge-base, multipart).
 * The backend answers 202 right away and chunks + embeds (or builds the graph) in the background,
 * so the list is polled while any file is still "processing".
 */
function KnowledgeFiles({ agentId, token }: { agentId: string; token: string | null }) {
  const [files, setFiles] = useState<KnowledgeBaseFile[] | null>(null);
  const [picked, setPicked] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      const res = await apiFetch<KnowledgeBaseFile[]>(`/agents/${agentId}/knowledge-base`, { token });
      setFiles(res);
    } catch (err) {
      setMessage({
        kind: "error",
        text: err instanceof ApiClientError ? err.apiError.message : "Could not load documents.",
      });
    }
  }, [agentId, token]);

  useEffect(() => {
    if (!token) return;
    // Fetch-on-mount: load() sets state only after the request resolves (same as the polling below).
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, [load, token]);

  const hasProcessing = files?.some((f) => f.status === "processing") ?? false;
  useEffect(() => {
    if (!hasProcessing) return;
    const id = setInterval(load, POLL_MS);
    return () => clearInterval(id);
  }, [hasProcessing, load]);

  function handlePick(e: React.ChangeEvent<HTMLInputElement>) {
    setMessage(null);
    const file = e.target.files?.[0] ?? null;
    if (file) {
      const lower = file.name.toLowerCase();
      if (!ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
        setMessage({ kind: "error", text: "Only .pdf and .txt files are supported." });
        e.target.value = "";
        setPicked(null);
        return;
      }
      if (file.size > MAX_FILE_BYTES) {
        setMessage({ kind: "error", text: "File is larger than 5 MB." });
        e.target.value = "";
        setPicked(null);
        return;
      }
    }
    setPicked(file);
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!picked) return;
    setUploading(true);
    setMessage(null);
    const form = new FormData();
    form.append("file", picked);
    try {
      const kb = await apiFetch<KnowledgeBaseFile>(`/agents/${agentId}/knowledge-base`, {
        method: "POST",
        token,
        body: form,
      });
      setFiles((prev) => [kb, ...(prev ?? [])]);
      setPicked(null);
      if (inputRef.current) inputRef.current.value = "";
      setMessage({ kind: "ok", text: `Uploaded ${kb.file_name}: processing in the background.` });
    } catch (err) {
      setMessage({ kind: "error", text: err instanceof ApiClientError ? err.apiError.message : "Upload failed." });
    } finally {
      setUploading(false);
    }
  }

  // K4: DELETE /agents/{id}/knowledge-base/{kbId}. Removes the chunks, the graph part (graph/hybrid), the original
  // file and the row. 409 while the file is processing; 502 if storage failed (the file stays listed, retry).
  async function handleDelete(f: KnowledgeBaseFile) {
    if (!window.confirm(`Delete ${f.file_name}? Its chunks are removed from the knowledge base and cannot be restored.`)) {
      return;
    }
    setDeletingId(f.id);
    setMessage(null);
    try {
      await apiFetch<void>(`/agents/${agentId}/knowledge-base/${f.id}`, { method: "DELETE", token });
      setFiles((prev) => (prev ?? []).filter((x) => x.id !== f.id));
      setMessage({ kind: "ok", text: `Deleted ${f.file_name}.` });
    } catch (err) {
      setMessage({ kind: "error", text: err instanceof ApiClientError ? err.apiError.message : "Delete failed." });
      load();
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <form onSubmit={handleUpload} className="card stack-md" style={{ marginTop: 16, maxWidth: 760 }}>
      <div className="row">
        <span className="mono faint">04</span>
        <span style={{ fontWeight: 500 }}>Documents</span>
        <span className="spacer" />
        <span className="badge">{files ? `${files.length} file(s)` : "-"}</span>
      </div>
      <p className="faint" style={{ fontSize: "var(--t-2)", margin: 0 }}>
        .pdf (with a text layer) or .txt, up to 5 MB. Each file is chunked with the <b>saved</b> config above. Each
        upload adds a new copy: delete the old file before uploading a new version of it.
      </p>
      <div className="row">
        <input
          ref={inputRef}
          className="input"
          style={{ flex: 1 }}
          type="file"
          accept={ALLOWED_EXTENSIONS.join(",")}
          onChange={handlePick}
        />
        <button type="submit" className="btn btn-primary" disabled={uploading || !picked}>
          {uploading ? "Uploading..." : "Upload"}
        </button>
      </div>
      {message && (
        <p style={{ margin: 0, color: message.kind === "ok" ? "var(--accent)" : "var(--danger)" }}>{message.text}</p>
      )}
      {files && files.length === 0 && <p className="faint" style={{ margin: 0 }}>No document yet.</p>}
      {files && files.length > 0 && (
        <div className="stack-sm">
          {files.map((f) => (
            <div key={f.id} className="row" style={{ fontSize: "var(--t-2)" }}>
              <span className="mono" style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {f.file_name}
              </span>
              <span className="faint mono" style={{ fontSize: "var(--t-1)" }} title="Knowledge base type and chunking used">
                {chunkingLabel(f)}
              </span>
              <span className="faint mono" style={{ fontSize: "var(--t-1)" }}>
                {new Date(f.created_at).toLocaleString("vi-VN")}
              </span>
              <span className={STATUS_BADGE[f.status]}>{f.status}</span>
              <button
                type="button"
                className="btn btn-sm btn-danger"
                disabled={f.status === "processing" || deletingId !== null}
                title={f.status === "processing" ? "Wait until the file is ready or failed" : "Delete this document"}
                onClick={() => handleDelete(f)}
              >
                {deletingId === f.id ? "Deleting..." : "Delete"}
              </button>
            </div>
          ))}
          {files.some((f) => f.status === "failed") && (
            <p className="faint" style={{ fontSize: "var(--t-1)", margin: 0 }}>
              Failed: the file had no extractable text, produced too many chunks, or the RAG service was unavailable.
            </p>
          )}
        </div>
      )}
    </form>
  );
}

/** "vector · auto → structure"; files uploaded before V9 have no record. */
function chunkingLabel(f: KnowledgeBaseFile): string {
  const used = f.chunking_used;
  if (!used) return "-";
  const requested = used.requested_method ?? "default";
  const method = used.method && used.method !== requested ? `${requested} → ${used.method}` : used.method ?? requested;
  return `${used.kb_type} · ${method}${used.params?.metadata_prefix === true ? " · title+headings" : ""}`;
}

interface RetrievalHit {
  rank?: number;
  source_file: string;
  chunk_index: number;
  distance: number;
  text: string;
  /** K5: "document title > headings" stored with the chunk (null for files uploaded before it existed). */
  context?: string | null;
  heading_path?: string[] | null;
  start_char?: number | null;
  end_char?: number | null;
}

type DistanceKind = "cosine" | "graph" | "rrf";

interface RetrievalTestResult {
  kb_type: KbType;
  /** null when the saved Retrieve step uses a context budget. */
  top_k: number | null;
  context_chars?: number | null;
  distance_kind?: DistanceKind;
  hits: RetrievalHit[];
}

const DISTANCE_LABEL: Record<DistanceKind, string> = {
  cosine: "cosine distance",
  graph: "graph distance",
  rrf: "fused rank distance",
};

/**
 * Retrieval test (idea from Dify): shows which chunks the saved config retrieves for a question.
 * No answer is generated and no credit is charged (one embedding call for vector agents; one gpt-4o-mini
 * call when "Rewrite question" is on), so creators can tune chunking / top-k / kb type before chatting.
 */
function RetrievalTest({ agentId, token }: { agentId: string; token: string | null }) {
  const [question, setQuestion] = useState("");
  // Empty = run the saved pipeline as is (context budget included). A value makes the backend use top-k and drop
  // the context budget, so only send it when the creator asks for it (K3: UI must match what chat and the runner use).
  const [topKOverride, setTopKOverride] = useState("");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<RetrievalTestResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleRun(e: React.FormEvent) {
    e.preventDefault();
    setRunning(true);
    setError(null);
    try {
      const res = await apiFetch<RetrievalTestResult>(`/agents/${agentId}/rag-config/retrieval-test`, {
        method: "POST",
        token,
        body: { question, top_k: topKOverride.trim() === "" ? undefined : Number(topKOverride) },
      });
      setResult(res);
    } catch (err) {
      setResult(null);
      setError(err instanceof ApiClientError ? err.apiError.message : "Retrieval test failed.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <form onSubmit={handleRun} className="card stack-md" style={{ marginTop: 16, maxWidth: 760 }}>
      <div className="row">
        <span className="mono faint">05</span>
        <span style={{ fontWeight: 500 }}>Retrieval test</span>
      </div>
      <p className="faint" style={{ fontSize: "var(--t-2)", margin: 0 }}>
        Runs the <b>saved</b> pipeline up to the LLM call (save first if you changed it): no answer is generated and
        no credit is charged. If &quot;Rewrite question&quot; is on, each test still makes one gpt-4o-mini call to
        rewrite the question. Lower distance = closer to the question.
      </p>
      <div className="row">
        <input
          className="input"
          style={{ flex: 1 }}
          maxLength={2000}
          placeholder="Type a question your users might ask"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          required
        />
        <input
          className="input"
          style={{ width: 130 }}
          type="number"
          min={1}
          max={20}
          placeholder="top-k: saved"
          title="Leave empty to use the saved pipeline (context budget). A number tests top-k instead."
          value={topKOverride}
          onChange={(e) => setTopKOverride(e.target.value)}
        />
        <button type="submit" className="btn" disabled={running || question.trim() === ""}>
          {running ? "Searching..." : "Test"}
        </button>
      </div>
      {error && <p style={{ margin: 0, color: "var(--danger)" }}>{error}</p>}
      {result && (
        <div className="stack-sm">
          <div className="faint mono" style={{ fontSize: "var(--t-1)" }}>
            {result.kb_type} -{" "}
            {result.context_chars != null ? `context budget ${result.context_chars} chars` : `top ${result.top_k}`} -{" "}
            {result.hits.length} chunk(s), {result.hits.reduce((n, h) => n + h.text.length, 0)} chars
          </div>
          {result.hits.length === 0 && <p className="faint" style={{ margin: 0 }}>No chunk found.</p>}
          {result.hits.map((h, i) => (
            <div key={`${h.source_file}-${h.chunk_index}-${i}`} className="card">
              <div className="row mono faint" style={{ fontSize: "var(--t-1)" }}>
                <span>
                  #{h.rank ?? i + 1} {h.source_file} / chunk {h.chunk_index}
                  {h.start_char != null && h.end_char != null && ` / chars ${h.start_char}-${h.end_char}`}
                </span>
                <span className="spacer" />
                <span>
                  {DISTANCE_LABEL[result.distance_kind ?? "cosine"]} {h.distance.toFixed(3)}
                </span>
              </div>
              {(h.context || (h.heading_path && h.heading_path.length > 0)) && (
                <div className="mono dim" style={{ fontSize: "var(--t-1)", marginTop: 4 }}>
                  {h.context ?? h.heading_path?.join(" > ")}
                </div>
              )}
              <p style={{ margin: "6px 0 0", whiteSpace: "pre-wrap", fontSize: "var(--t-2)" }}>
                {h.text.length > 400 ? `${h.text.slice(0, 400)}...` : h.text}
              </p>
            </div>
          ))}
        </div>
      )}
    </form>
  );
}
