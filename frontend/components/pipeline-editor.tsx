"use client";

import { useState } from "react";
import { PIPELINE_STEPS, type PipelineParams, type PipelineStepName, type RagPipelineStep } from "@/lib/api/types";

/** What each module does, in the words the creator sees. `ready: false` = backend accepts it but nothing runs yet. */
const MODULES: Record<
  PipelineStepName,
  { label: string; help: string; ready: boolean; params?: ParamField[] }
> = {
  detect_language: {
    label: "Detect language",
    help: "Guesses the question language (no LLM call) and tells the model to answer in it.",
    ready: true,
  },
  rewrite_query: {
    label: "Rewrite question",
    help: "Rewrites the question into a search query (one extra gpt-4o-mini call, logged, not charged to the user).",
    ready: true,
    params: [
      {
        key: "use_history",
        label: "Use chat history",
        kind: "boolean",
        note: "lets follow-up questions (\"and the other one?\") find the right passages",
      },
      { key: "history_turns", label: "History messages", kind: "int", min: 1, max: 10, note: "1-10, empty = 4" },
    ],
  },
  recall_memory: {
    label: "Recall user memory",
    help:
      "Adds what the agent remembers about this user from earlier chats (long-term memory, as data, not instructions). While on, each reply also saves new durable facts about the user (one extra gpt-4o-mini call, logged, not charged). Users can view and delete their memories in the chat page.",
    ready: true,
    params: [{ key: "top_k", label: "Memories", kind: "int", min: 1, max: 5, note: "1-5, empty = 3" }],
  },
  retrieve: {
    label: "Retrieve from knowledge base",
    help:
      "Finds passages in the knowledge base. Top-k is set above; a context budget takes passages by total characters instead. Keyword search adds a BM25 ranking (exact words: names, numbers, rare terms) and merges it with the vector ranking (RRF); relevance is still judged by the vector distance.",
    ready: true,
    params: [
      { key: "context_chars", label: "Context budget (chars)", kind: "int", min: 500, max: 20000, note: "empty = use top-k" },
      { key: "bm25", label: "Add keyword search (BM25)", kind: "boolean", note: "vector knowledge base only, no extra cost" },
      {
        key: "bm25_metadata",
        label: "Keyword search also matches document title and headings",
        kind: "boolean",
        note: "needs BM25, no extra cost, no re-upload",
      },
    ],
  },
  filter_relevance: {
    label: "Filter by relevance",
    help:
      "Decides whether the documents cover the question by how close the passages are. If none is close enough, the agent says its documents do not cover the question and suggests other questions instead of answering from general knowledge. Empty = platform default.",
    ready: true,
    params: [
      { key: "max_distance", label: "Max distance", kind: "number", min: 0.01, max: 2, note: "empty = platform default, stricter for short chunks; smaller = stricter" },
      { key: "gate_only", label: "Keep all passages once one is close enough", kind: "optionalBoolean" },
    ],
  },
  build_context: {
    label: "Build reference context",
    help: "Puts the passages into the prompt as marked reference data, not instructions.",
    ready: true,
  },
  web_search: {
    label: "Offer web search",
    help:
      "When the documents do not cover a question, offers a \"search the web\" button. Nothing is searched unless the user clicks it (or answers \"ok\"); that answer lists web links and costs more credit than a normal reply (the excerpts count as input). Needs \"Filter by relevance\".",
    ready: true,
  },
  call_llm: {
    label: "Call LLM",
    help: "Turn off to make the chat only list the sources found (no answer, no credit charged).",
    ready: true,
  },
};

interface ParamField {
  key: string;
  label: string;
  kind: "int" | "number" | "boolean" | "optionalBoolean";
  min?: number;
  max?: number;
  note?: string;
}

/** Fresh list in canonical order, defaults from the backend (RagConfigOptions.PIPELINE_DEFAULTS). */
export const DEFAULT_PIPELINE: RagPipelineStep[] = PIPELINE_STEPS.map((step) => ({
  step,
  enabled: ["retrieve", "filter_relevance", "build_context", "web_search", "call_llm"].includes(step),
  // TASK-83 measured a 5000-char context budget (at most 20 chunks) instead of a fixed top-k.
  params: (step === "retrieve" ? { context_chars: 5000 } : {}) as PipelineParams,
}));

/** Index where `step` goes so canonical order is kept among the enabled modules (call_llm stays last). */
function canonicalInsertIndex(steps: RagPipelineStep[], step: PipelineStepName): number {
  const rank = PIPELINE_STEPS.indexOf(step);
  const next = steps.findIndex((s) => s.enabled && PIPELINE_STEPS.indexOf(s.step) > rank);
  return next === -1 ? steps.length : next;
}

/** Drop empty params so the backend gets only what the creator set. */
export function cleanPipeline(steps: RagPipelineStep[]): RagPipelineStep[] {
  return steps.map((s) => ({ step: s.step, enabled: s.enabled, params: { ...(s.params ?? {}) } }));
}

interface PipelineEditorProps {
  steps: RagPipelineStep[];
  onChange: (steps: RagPipelineStep[]) => void;
}

/**
 * D21 (c): drag-and-drop pipeline. Enabled modules form the flow and can be reordered by dragging (or the arrow
 * buttons, for keyboard use); the rest sit in "Available modules" with an Add button. `call_llm` is pinned last
 * (the backend requires it) and only has an on/off switch. The backend checks the order rules and answers 400
 * with the rule that was broken, which the parent form shows.
 */
export function PipelineEditor({ steps, onChange }: PipelineEditorProps) {
  const [dragging, setDragging] = useState<PipelineStepName | null>(null);
  const [over, setOver] = useState<PipelineStepName | null>(null);

  const movable = steps.filter((s) => s.enabled && s.step !== "call_llm");
  const available = steps.filter((s) => !s.enabled && s.step !== "call_llm");
  const callLlm = steps.find((s) => s.step === "call_llm");

  function update(name: PipelineStepName, patch: Partial<RagPipelineStep>) {
    // web_search hangs off filter_relevance (backend rule): removing the filter removes it too.
    const dropWeb = name === "filter_relevance" && patch.enabled === false;
    onChange(
      steps.map((s) =>
        s.step === name ? { ...s, ...patch } : dropWeb && s.step === "web_search" ? { ...s, enabled: false } : s,
      ),
    );
  }

  function setParam(name: PipelineStepName, key: string, value: number | boolean | undefined) {
    const step = steps.find((s) => s.step === name);
    const params: PipelineParams = { ...(step?.params ?? {}) };
    if (value === undefined) delete params[key];
    else params[key] = value;
    update(name, { params });
  }

  /** Move `name` so it sits at the position of `target` (both enabled, call_llm excluded). */
  function moveTo(name: PipelineStepName, target: PipelineStepName) {
    if (name === target) return;
    const rest = steps.filter((s) => s.step !== name);
    const moved = steps.find((s) => s.step === name)!;
    const at = rest.findIndex((s) => s.step === target);
    const from = steps.findIndex((s) => s.step === name);
    const to = steps.findIndex((s) => s.step === target);
    // Dragging down puts it after the target, dragging up before it.
    rest.splice(from < to ? at + 1 : at, 0, moved);
    onChange(rest);
  }

  function nudge(name: PipelineStepName, dir: -1 | 1) {
    const i = movable.findIndex((s) => s.step === name);
    const target = movable[i + dir];
    if (target) moveTo(name, target.step);
  }

  function add(name: PipelineStepName) {
    const rest = steps.filter((s) => s.step !== name);
    const moved = { ...steps.find((s) => s.step === name)!, enabled: true };
    // call_llm is always last: never insert after it.
    const at = Math.min(canonicalInsertIndex(rest, name), rest.findIndex((s) => s.step === "call_llm"));
    rest.splice(at, 0, moved);
    onChange(rest);
  }

  function paramInput(name: PipelineStepName, field: ParamField, params: PipelineParams | null | undefined) {
    const value = params?.[field.key];
    if (field.kind === "boolean") {
      return (
        <label className="row" style={{ gap: 6 }}>
          <input type="checkbox" checked={value === true} onChange={(e) => setParam(name, field.key, e.target.checked)} />
          <span>{field.label}</span>
          {field.note && <span className="faint">({field.note})</span>}
        </label>
      );
    }
    if (field.kind === "optionalBoolean") {
      // Three states: unset follows the platform default, which the browser does not know.
      return (
        <label className="row" style={{ gap: 6 }}>
          <span>{field.label}</span>
          <select
            className="input"
            value={typeof value === "boolean" ? String(value) : ""}
            onChange={(e) => setParam(name, field.key, e.target.value === "" ? undefined : e.target.value === "true")}
          >
            <option value="">Platform default</option>
            <option value="true">Yes</option>
            <option value="false">No, drop far passages</option>
          </select>
        </label>
      );
    }
    return (
      <label className="row" style={{ gap: 6 }}>
        <span>{field.label}</span>
        <input
          className="input"
          style={{ width: 90 }}
          type="number"
          min={field.min}
          max={field.max}
          // "any": with min 0.01 a 0.05 step made 0.5/0.67 invalid and the browser silently blocked Save
          step={field.kind === "number" ? "any" : 1}
          value={typeof value === "number" ? value : ""}
          onChange={(e) => {
            const raw = e.target.value;
            setParam(name, field.key, raw === "" ? undefined : Number(raw));
          }}
        />
        {field.note && <span className="faint">({field.note})</span>}
      </label>
    );
  }

  const flow = [
    "Question",
    ...steps.filter((s) => s.enabled && s.step !== "call_llm").map((s) => MODULES[s.step].label),
    callLlm?.enabled ? "LLM answer" : "Sources only",
  ];

  return (
    <div className="stack-sm">
      <div className="pipe-flow" aria-label="Pipeline flow">
        {flow.map((label, i) => (
          <span key={`${label}-${i}`} className="row" style={{ gap: 6 }}>
            {i > 0 && <span className="faint">→</span>}
            <span className={`badge ${i === 0 || i === flow.length - 1 ? "" : "badge-accent"}`}>{label}</span>
          </span>
        ))}
      </div>

      <ol className="pipe-list">
        {movable.map((s, i) => {
          const mod = MODULES[s.step];
          return (
            <li
              key={s.step}
              className={`pipe-item${dragging === s.step ? " is-dragging" : ""}${over === s.step && dragging !== s.step ? " is-over" : ""}`}
              draggable
              onDragStart={(e) => {
                e.dataTransfer.effectAllowed = "move";
                setDragging(s.step);
              }}
              onDragEnd={() => {
                setDragging(null);
                setOver(null);
              }}
              onDragOver={(e) => {
                e.preventDefault();
                setOver(s.step);
              }}
              onDrop={(e) => {
                e.preventDefault();
                if (dragging) moveTo(dragging, s.step);
                setDragging(null);
                setOver(null);
              }}
            >
              <div className="row">
                <span className="pipe-handle" aria-hidden title="Drag to reorder">⋮⋮</span>
                <span className="mono faint">{i + 1}.</span>
                <span style={{ fontWeight: 500 }}>{mod.label}</span>
                {!mod.ready && <span className="badge">not active yet</span>}
                <span className="spacer" />
                <button type="button" className="btn" aria-label={`Move ${mod.label} up`} disabled={i === 0} onClick={() => nudge(s.step, -1)}>↑</button>
                <button
                  type="button"
                  className="btn"
                  aria-label={`Move ${mod.label} down`}
                  disabled={i === movable.length - 1}
                  onClick={() => nudge(s.step, 1)}
                >
                  ↓
                </button>
                <button type="button" className="btn" aria-label={`Remove ${mod.label}`} onClick={() => update(s.step, { enabled: false })}>
                  Remove
                </button>
              </div>
              <div className="faint" style={{ fontSize: "var(--t-1)" }}>{mod.help}</div>
              {mod.params && (
                <div className="row" style={{ gap: 18, flexWrap: "wrap", fontSize: "var(--t-2)" }}>
                  {mod.params.map((f) => (
                    <span key={f.key}>{paramInput(s.step, f, s.params)}</span>
                  ))}
                </div>
              )}
            </li>
          );
        })}
        {callLlm && (
          <li className="pipe-item pipe-pinned">
            <label className="row" style={{ cursor: "pointer" }}>
              <input type="checkbox" checked={callLlm.enabled} onChange={(e) => update("call_llm", { enabled: e.target.checked })} />
              <span className="mono faint">{movable.length + 1}.</span>
              <span style={{ fontWeight: 500 }}>{MODULES.call_llm.label}</span>
              <span className="badge">always last</span>
            </label>
            <div className="faint" style={{ fontSize: "var(--t-1)" }}>{MODULES.call_llm.help}</div>
          </li>
        )}
      </ol>

      {available.length > 0 && (
        <div>
          <div className="label">Available modules</div>
          <div className="stack-sm">
            {available.map((s) => (
              <div key={s.step} className="row">
                <button type="button" className="btn" disabled={!MODULES[s.step].ready} onClick={() => add(s.step)}>
                  + Add
                </button>
                <span>{MODULES[s.step].label}</span>
                {!MODULES[s.step].ready && <span className="badge">coming soon</span>}
                <span className="faint" style={{ fontSize: "var(--t-1)" }}>{MODULES[s.step].help}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
