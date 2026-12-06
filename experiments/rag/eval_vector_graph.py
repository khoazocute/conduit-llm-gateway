"""TASK-81: so sánh đường vector (pgvector) với đường graph (Neo4j) theo BẢN ĐĂNG KÝ TRƯỚC
(docs/tasks/2026-11-16/log-hung.md, mục "04/12/2026: bản đăng ký trước TASK-81", commit 1f5d7bd).

20 câu hỏi Qasper trên 16 bài báo (data/task81_qasper.jsonl), MỘT agent chứa cả 16 bài, cùng cách cắt
`fixed` size 1000 overlap 0. Chỉ số và cách tính dùng lại của TASK-76 (eval_chunking.question_metrics).

Chế độ (--embed):
  count  KHÔNG gọi API: đếm token embedding (tiktoken) và ước chi phí nạp graph theo số đoạn. Chạy trước để xin duyệt.
  fake   KHÔNG gọi API, KHÔNG cần dịch vụ: vector giả và graph giả, chỉ kiểm logic script. Số liệu vô nghĩa.
  real   Gọi `text-embedding-3-small` qua LiteLLM và ai-service (/graph/ingest dùng gpt-4o-mini, /graph/query).
         Cần: LiteLLM :4000, ai-service :8000 (AI_SERVICE_URL), Neo4j :7687, LITELLM_MASTER_KEY, AI_SERVICE_TOKEN.

Ví dụ:
  python -I experiments/rag/eval_vector_graph.py --embed count
  python -I experiments/rag/eval_vector_graph.py --embed fake
  python -I experiments/rag/eval_vector_graph.py --embed real
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import datetime as dt
import hashlib
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request
import uuid

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval_chunking as ec  # noqa: E402  (Embedder, question_metrics, paired_bootstrap, chunk)

CHUNKING = ("fixed", {"size": 1000, "overlap": 0})
TOP_K = 10
KS = ec.KS
PRICE_IN, PRICE_OUT = 0.00000015, 0.0000006  # USD / token, gpt-4o-mini (docs/model-pricing-sources.md)
COST_CAP_USD = 0.25  # trần cứng Hùng duyệt 04/12
# Ước theo lần chạy thật 30/11: 4 đoạn -> 860 token vào (gồm prompt hệ thống), 1.383 token ra.
EST_COMPLETION_PER_CHUNK = 350
DATA = HERE / "data" / "task81_qasper.jsonl"
METRICS = [f"recall@{k}" for k in KS] + ["mrr@10", "ndcg@10", f"recall@{ec.BUDGET_CHARS}c"]


def load():
    rows = [json.loads(line) for line in open(DATA, encoding="utf-8")]
    docs = {r["doc_id"]: r["document"] for r in rows}
    questions = [{"qid": r["qid"], "doc_id": r["doc_id"], "question": r["question"], "evidence": r["evidence"]}
                 for r in rows]
    chunks = {}
    for doc_id, text in docs.items():
        cs = ec.chunk(text, CHUNKING[0], dict(CHUNKING[1]))
        for c in cs:
            assert text[c.start_char:c.end_char] == c.text, "đoạn không khớp văn bản gốc (bất biến vị trí)"
        chunks[doc_id] = cs
    return docs, questions, chunks


# ---------------------------------------------------------------------------------------------
# Vector
# ---------------------------------------------------------------------------------------------


def rank_vector(embedder, docs, questions, chunks):
    items = [(d, c) for d, cs in chunks.items() for c in cs]
    vecs = embedder([c.text for _, c in items])
    mat = np.vstack(vecs)
    mat = mat / np.linalg.norm(mat, axis=1, keepdims=True)
    meta = [(d, c.start_char, c.end_char, len(c.text)) for d, c in items]
    q_vecs = embedder([q["question"] for q in questions])
    ranked_by_q = {}
    for q, qv in zip(questions, q_vecs):
        qv = qv / np.linalg.norm(qv)
        order = np.argsort(-(mat @ qv), kind="stable")
        ranked_by_q[q["qid"]] = [meta[i] for i in order]
    return ranked_by_q


# ---------------------------------------------------------------------------------------------
# Graph (ai-service)
# ---------------------------------------------------------------------------------------------


def _ai(path, *, token, data=None, files=None, json_body=None, timeout=900):
    base = os.environ.get("AI_SERVICE_URL", "http://localhost:8000").rstrip("/")
    headers = {"X-Internal-Token": token}
    if json_body is not None:
        body = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json"
    else:
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in (data or {}).items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, (fname, content) in (files or {}).items():
            parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fname}"\r\n'
                          f'Content-Type: text/plain\r\n\r\n').encode() + content + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        body = b"".join(parts)
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    req = urllib.request.Request(f"{base}{path}", data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def ingest_graph(docs, agent_id, token, workers=4, accept_failed=False):
    """Nạp từng bài. Mỗi bài thử tối đa 2 lần; lỗi lần 2 -> dừng ngay (giữ phần đã nạp, xem log)."""
    stats = {}

    def one(item):
        doc_id, text = item
        kb_id = str(uuid.uuid4())
        for attempt in (1, 2):
            t0 = time.perf_counter()
            try:
                r = _ai("/graph/ingest", token=token,
                        data={"agent_id": agent_id, "knowledge_base_id": kb_id, "method": CHUNKING[0],
                              "params": json.dumps(CHUNKING[1])},
                        files={"file": (f"{doc_id}.txt", text.encode("utf-8"))})
                r["seconds"] = round(time.perf_counter() - t0, 1)
                return doc_id, r
            except (urllib.error.URLError, TimeoutError) as exc:
                if attempt == 2:
                    return doc_id, {"error": f"{type(exc).__name__}: {exc}"}
                time.sleep(3)

    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        for doc_id, r in pool.map(one, docs.items()):
            stats[doc_id] = r
            if "error" in r:
                print(f"  [graph] {doc_id}: LỖI {r['error']}")
            else:
                print(f"  [graph] {doc_id}: {r['chunks']} đoạn, {r['entities']} thực thể, {r['relations']} quan hệ, "
                      f"{r['prompt_tokens']}+{r['completion_tokens']} token, {r['seconds']}s")
    failed = [d for d, r in stats.items() if "error" in r]
    if failed and not accept_failed:
        sys.exit(f"Nạp graph lỗi ở {len(failed)} bài: {failed}. Dừng; chạy lại chỉ cần nạp lại các bài lỗi.")
    return stats


def rank_graph(questions, chunks, agent_id, token):
    where = {(d, c.index): (d, c.start_char, c.end_char, len(c.text)) for d, cs in chunks.items() for c in cs}
    ranked_by_q = {}
    for q in questions:
        r = _ai("/graph/query", token=token, timeout=120,
                json_body={"agent_id": agent_id, "question": q["question"], "top_k": TOP_K})
        ranked = []
        for h in r["chunks"]:
            doc_id = h["source_file"].rsplit(".txt", 1)[0]
            ranked.append(where[(doc_id, h["chunk_index"])])
        ranked_by_q[q["qid"]] = ranked
    return ranked_by_q


def cleanup_graph(agent_id):
    from neo4j import GraphDatabase
    driver = GraphDatabase.driver(os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
                                  auth=(os.environ.get("NEO4J_USER", "neo4j"),
                                        os.environ.get("NEO4J_PASSWORD", "conduit-dev-neo4j")))
    with driver.session() as s:
        s.run("MATCH (n {agent_id: $a}) DETACH DELETE n", a=agent_id)
    driver.close()


def fake_graph(questions, chunks):
    """Graph giả cho chế độ fake: chọn đoạn theo băm câu hỏi; vài câu trả rỗng. Chỉ để kiểm logic."""
    allc = [(d, c.start_char, c.end_char, len(c.text)) for d, cs in chunks.items() for c in cs]
    out = {}
    for q in questions:
        h = int(hashlib.sha256(q["qid"].encode()).hexdigest()[:8], 16)
        if h % 5 == 0:
            out[q["qid"]] = []
            continue
        rng = np.random.default_rng(h)
        out[q["qid"]] = [allc[i] for i in rng.permutation(len(allc))[:TOP_K]]
    return out


# ---------------------------------------------------------------------------------------------
# Chấm và báo cáo
# ---------------------------------------------------------------------------------------------


def evaluate(name, ranked_by_q, questions):
    rows, mats = [], []
    for q in questions:
        m = ec.question_metrics(ranked_by_q[q["qid"]], q)
        rows.append({"path": name, "qid": q["qid"], "returned": len(ranked_by_q[q["qid"]]),
                     **{k: round(v, 4) for k, v in m.items()}})
        mats.append(m)
    mean = {k: round(float(np.mean([m[k] for m in mats])), 4) for k in METRICS}
    return rows, mean


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--embed", choices=["count", "fake", "real"], required=True)
    ap.add_argument("--cache", default=str(HERE / "cache" / "embeddings.sqlite"))
    ap.add_argument("--workers", type=int, default=4, help="số bài nạp graph song song (real)")
    ap.add_argument("--keep-graph", action="store_true", help="không xóa đồ thị của lần chạy khỏi Neo4j")
    args = ap.parse_args()

    docs, questions, chunks = load()
    n_chunks = sum(len(c) for c in chunks.values())
    print(f"{len(questions)} câu hỏi, {len(docs)} bài, {sum(len(t) for t in docs.values()):,} ký tự, {n_chunks} đoạn "
          f"({CHUNKING[0]} {CHUNKING[1]})")
    embedder = ec.Embedder(args.embed, pathlib.Path(args.cache))

    if args.embed == "count":
        rank_vector(embedder, docs, questions, chunks)
        emb_cost = embedder.needed_tokens / 1e6 * ec.PRICE_PER_MTOK
        sys.path.insert(0, str(HERE.parent.parent / "ai-service"))
        from graph import EXTRACT_SYSTEM_PROMPT
        sys_tokens = embedder.tokens(EXTRACT_SYSTEM_PROMPT)
        prompt = sum(sys_tokens + embedder.tokens(c.text) for cs in chunks.values() for c in cs)
        completion = n_chunks * EST_COMPLETION_PER_CHUNK
        graph_cost = prompt * PRICE_IN + completion * PRICE_OUT
        print(f"\nVECTOR: {len(embedder.needed_texts)} đoạn/câu chưa có trong cache, {embedder.needed_tokens:,} token "
              f"-> ~${emb_cost:.4f}")
        print(f"GRAPH : {n_chunks} lượt gpt-4o-mini, ~{prompt:,} token vào + ~{completion:,} token ra "
              f"-> ~${graph_cost:.4f}")
        total = emb_cost + graph_cost
        print(f"TỔNG ước tính ~${total:.4f} (trần duyệt ${COST_CAP_USD}) -> {'TRONG trần' if total <= COST_CAP_USD else 'VƯỢT trần, DỪNG'}")
        return

    t0 = time.perf_counter()
    ranked_vec = rank_vector(embedder, docs, questions, chunks)
    vec_seconds = round(time.perf_counter() - t0, 1)

    agent_id = str(uuid.uuid4())
    token = os.environ.get("AI_SERVICE_TOKEN", "dev-only-ai-service-token")
    graph_stats, graph_seconds = {}, 0.0
    if args.embed == "fake":
        ranked_graph = fake_graph(questions, chunks)
    else:
        print(f"\nNạp graph (agent {agent_id}) ...")
        t0 = time.perf_counter()
        graph_stats = ingest_graph(docs, agent_id, token, workers=args.workers)
        graph_seconds = round(time.perf_counter() - t0, 1)
        g_cost = sum(s["prompt_tokens"] * PRICE_IN + s["completion_tokens"] * PRICE_OUT for s in graph_stats.values())
        print(f"Nạp graph xong: ${g_cost:.4f}, {graph_seconds}s")
        if g_cost > COST_CAP_USD:
            print(f"!! VƯỢT trần ${COST_CAP_USD}: dừng trước khi truy hồi.")
        ranked_graph = rank_graph(questions, chunks, agent_id, token)
        if not args.keep_graph:
            cleanup_graph(agent_id)

    rows_v, mean_v = evaluate("vector", ranked_vec, questions)
    rows_g, mean_g = evaluate("graph", ranked_graph, questions)
    empty = sum(1 for r in rows_g if r["returned"] == 0)

    a = np.array([r["recall@5"] for r in rows_v])
    b = np.array([r["recall@5"] for r in rows_g])
    a10 = np.array([r["recall@10"] for r in rows_v])
    b10 = np.array([r["recall@10"] for r in rows_g])
    paired = {
        "recall@5": {"vector_minus_graph": round(float((a - b).mean()), 4),
                     "ci95": [round(x, 4) for x in ec.paired_bootstrap(a, b)],
                     "vector_only": int(((a > 0) & (b == 0)).sum()), "graph_only": int(((b > 0) & (a == 0)).sum()),
                     "both": int(((a > 0) & (b > 0)).sum()), "neither": int(((a == 0) & (b == 0)).sum())},
        "recall@10": {"vector_minus_graph": round(float((a10 - b10).mean()), 4),
                      "ci95": [round(x, 4) for x in ec.paired_bootstrap(a10, b10)]},
    }

    g_prompt = sum(s.get("prompt_tokens", 0) for s in graph_stats.values())
    g_completion = sum(s.get("completion_tokens", 0) for s in graph_stats.values())
    g_cost = g_prompt * PRICE_IN + g_completion * PRICE_OUT
    v_cost = embedder.api_tokens / 1e6 * ec.PRICE_PER_MTOK
    summary = [
        {"path": "vector", **mean_v, "questions": len(questions), "empty_questions": 0,
         "ingest_cost_usd": round(v_cost, 5), "ingest_seconds": vec_seconds,
         "ingest_tokens": embedder.api_tokens, "chunks": n_chunks, "entities": "", "relations": ""},
        {"path": "graph", **mean_g, "questions": len(questions), "empty_questions": empty,
         "ingest_cost_usd": round(g_cost, 5), "ingest_seconds": graph_seconds,
         "ingest_tokens": g_prompt + g_completion, "chunks": n_chunks,
         "entities": sum(s.get("entities", 0) for s in graph_stats.values()),
         "relations": sum(s.get("relations", 0) for s in graph_stats.values())},
    ]
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = HERE / "results" / f"vector-graph-{args.embed}-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "summary.csv", summary)
    write_csv(out / "per_question.csv", rows_v + rows_g)
    info = {"timestamp": stamp, "mode": args.embed, "chunking": CHUNKING, "top_k": TOP_K, "questions": len(questions),
            "docs": len(docs), "chunks": n_chunks, "agent_id": agent_id if args.embed == "real" else None,
            "embedding_requests": embedder.calls, "embedding_tokens": embedder.api_tokens,
            "embedding_cost_usd": round(v_cost, 5), "graph_prompt_tokens": g_prompt, "graph_completion_tokens": g_completion,
            "graph_cost_usd": round(g_cost, 5), "total_cost_usd": round(v_cost + g_cost, 5), "cost_cap_usd": COST_CAP_USD,
            "paired": paired, "graph_per_doc": graph_stats,
            "note": "fake = vector và graph giả, KHÔNG phải kết quả" if args.embed == "fake" else ""}
    (out / "run_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n" + "path    " + "  ".join(f"{m:>10}" for m in METRICS))
    for s in summary:
        print(f"{s['path']:7} " + "  ".join(f"{s[m]:10.3f}" for m in METRICS))
    print(f"graph trả rỗng: {empty}/{len(questions)} câu")
    print(f"Recall@5 vector - graph: {paired['recall@5']}")
    print(f"Chi phí: vector ${v_cost:.4f}, graph ${g_cost:.4f}, tổng ${v_cost + g_cost:.4f} (trần ${COST_CAP_USD})")
    print(f"results -> {out}")


if __name__ == "__main__":
    main()
