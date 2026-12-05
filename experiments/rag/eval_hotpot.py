"""TASK-82: vector, graph (bản 1 và 2) và lai (RRF) trên câu hỏi CẦN GHÉP HAI ĐOẠN (HotpotQA), theo BẢN ĐĂNG KÝ TRƯỚC
(docs/tasks/2026-11-16/log-hung.md, mục "05/12/2026: bản đăng ký trước TASK-82").

Dữ liệu: HotpotQA dev, cấu hình "distractor" (7.405 câu; nguồn và mã SHA-256: data/README.md), bản parquet của
`hotpotqa/hotpot_qa` trên Hugging Face. 100 câu `bridge` + 100 câu `comparison` (seed 42); mỗi câu lấy 2 đoạn vàng
(supporting facts) và 2 đoạn gây nhiễu (seed 42) trong chính 10 đoạn của câu đó; MỘT agent chứa mọi đoạn (bỏ trùng theo
tiêu đề), mỗi đoạn là một "tài liệu" cắt `fixed` 1000 overlap 0 (giống TASK-76/81).

Bốn phương án: vector (pgvector, cosine), graph bản 1, graph bản 2 (ai-service /graph/query, tham số ranking), lai
(RRF chuẩn k = 60 trên thứ hạng của vector và graph bản 2, mỗi danh sách lấy 20 đoạn đầu).

Chỉ số chính: Recall-all@5 (cả 2 đoạn vàng nằm trong 5 đoạn đầu). Phụ: Recall-all@10, Recall-any@5, coverage@5,
MRR@10 (đoạn vàng đầu tiên), tỷ lệ graph trả rỗng, độ trễ truy hồi graph, chi phí và thời gian nạp.

Chế độ (--embed):
  count  KHÔNG gọi API: đếm token embedding (tiktoken), ước chi phí nạp graph. Chạy trước để đối chiếu trần.
  fake   KHÔNG gọi API, KHÔNG cần dịch vụ: vector giả và graph giả, chỉ kiểm logic script. Số liệu vô nghĩa.
  real   Gọi `text-embedding-3-small` qua LiteLLM và ai-service (/graph/ingest dùng gpt-4o-mini, /graph/query).
         Cần: LiteLLM :4000, ai-service :8000 (AI_SERVICE_URL), Neo4j :7687, LITELLM_MASTER_KEY, AI_SERVICE_TOKEN.

Ví dụ:
  experiments/rag/.venv/Scripts/python -I experiments/rag/eval_hotpot.py --embed count
  experiments/rag/.venv/Scripts/python -I experiments/rag/eval_hotpot.py --embed fake
  experiments/rag/.venv/Scripts/python -I experiments/rag/eval_hotpot.py --embed real
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import pathlib
import random
import sys
import time
import uuid

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval_chunking as ec  # noqa: E402  (Embedder, paired_bootstrap, chunk, PRICE_PER_MTOK)
import eval_vector_graph as evg  # noqa: E402  (ingest_graph, _ai, cleanup_graph, đơn giá, CHUNKING)

sys.path.insert(0, str(HERE.parent.parent / "ai-service"))
from chunking import normalize  # noqa: E402  (như prepare_data.py: văn bản đã normalize khớp vị trí của chunker)

PARQUET = HERE / "raw" / "hotpot" / "hotpot_dev_distractor.parquet"
SEED = 42
N_PER_TYPE = 100
N_DISTRACTORS = 2
DEPTH = 20          # mỗi danh sách xếp hạng lấy 20 đoạn đầu (để lai RRF)
RRF_K = 60          # Cormack, Clarke, Buettcher (SIGIR 2009)
TOP_K = 10          # đánh giá trên 10 đoạn đầu
COST_CAP_USD = 0.40  # trần cứng Hùng duyệt 05/12
EST_COMPLETION_PER_CHUNK = 470  # quan sát ở TASK-81: 210.070 token ra / 444 đoạn
METHODS = ["vector", "graph_v1", "graph_v2", "hybrid_rrf"]
TYPES = ["bridge", "comparison"]
METRICS = ["recall_all@5", "recall_all@10", "recall_any@5", "coverage@5", "mrr@10"]
COMPARISONS = [("graph_v1", "vector"), ("graph_v2", "vector"), ("hybrid_rrf", "vector"), ("graph_v2", "graph_v1")]


# ---------------------------------------------------------------------------------------------
# Dữ liệu
# ---------------------------------------------------------------------------------------------


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def doc_id_for(title: str) -> str:
    return "h" + hashlib.sha1(title.encode("utf-8")).hexdigest()[:12]


def load(n_per_type: int = N_PER_TYPE):
    import pyarrow.parquet as pq

    rows = pq.read_table(PARQUET, columns=["id", "question", "type", "supporting_facts", "context"]).to_pylist()
    rows.sort(key=lambda r: r["id"])
    rng = random.Random(SEED)
    picked, skipped = [], {}
    for typ in TYPES:
        cand = [r for r in rows if r["type"] == typ]
        valid = [r for r in cand if len(set(r["supporting_facts"]["title"])) == 2]
        skipped[typ] = len(cand) - len(valid)
        picked += rng.sample(valid, n_per_type)
    docs, questions = {}, []
    for r in picked:
        ctx = dict(zip(r["context"]["title"], r["context"]["sentences"]))
        gold = sorted(set(r["supporting_facts"]["title"]))
        assert all(t in ctx for t in gold), f"đoạn vàng không nằm trong ngữ cảnh: {r['id']}"
        others = sorted(t for t in ctx if t not in gold)
        for title in gold + rng.sample(others, N_DISTRACTORS):
            text = normalize(f"{title}\n\n" + " ".join(s.strip() for s in ctx[title] if s.strip()))
            docs.setdefault(doc_id_for(title), text)
        questions.append({"qid": r["id"], "type": r["type"], "question": r["question"],
                          "gold": [doc_id_for(t) for t in gold]})
    chunks = {}
    for doc_id, text in docs.items():
        cs = ec.chunk(text, evg.CHUNKING[0], dict(evg.CHUNKING[1]))
        for c in cs:
            assert text[c.start_char:c.end_char] == c.text, "đoạn không khớp văn bản gốc (bất biến vị trí)"
        chunks[doc_id] = cs
    return docs, questions, chunks, skipped


# ---------------------------------------------------------------------------------------------
# Xếp hạng. Một "mục" là (doc_id, chunk_index); mỗi phương án trả danh sách mục theo thứ tự giảm dần.
# ---------------------------------------------------------------------------------------------


def rank_vector(embedder, questions, chunks):
    items = [(d, c.index) for d, cs in chunks.items() for c in cs]
    texts = [c.text for cs in chunks.values() for c in cs]
    mat = np.vstack(embedder(texts))
    mat = mat / np.linalg.norm(mat, axis=1, keepdims=True)
    q_vecs = embedder([q["question"] for q in questions])
    out = {}
    for q, qv in zip(questions, q_vecs):
        qv = qv / np.linalg.norm(qv)
        order = np.argsort(-(mat @ qv), kind="stable")[:DEPTH]
        out[q["qid"]] = [items[i] for i in order]
    return out


def rank_graph(questions, agent_id, token, ranking):
    out, seconds = {}, []
    for q in questions:
        t0 = time.perf_counter()
        r = evg._ai("/graph/query", token=token, timeout=120,
                    json_body={"agent_id": agent_id, "question": q["question"], "top_k": DEPTH, "ranking": ranking})
        seconds.append(time.perf_counter() - t0)
        out[q["qid"]] = [(h["source_file"].rsplit(".txt", 1)[0], h["chunk_index"]) for h in r["chunks"]]
    return out, seconds


def fake_graph(questions, chunks, salt):
    allc = [(d, c.index) for d, cs in chunks.items() for c in cs]
    out = {}
    for q in questions:
        h = int(hashlib.sha256((salt + q["qid"]).encode()).hexdigest()[:8], 16)
        if h % 5 == 0:
            out[q["qid"]] = []
            continue
        rng = np.random.default_rng(h)
        out[q["qid"]] = [allc[i] for i in rng.permutation(len(allc))[:DEPTH]]
    return out


def rrf(vector_list, graph_list):
    """RRF chuẩn: điểm = tổng 1/(k + hạng) trên các danh sách chứa mục đó (hạng tính từ 1). Hòa điểm: mục đứng
    trước trong danh sách vector, rồi theo khóa mục (để kết quả xác định)."""
    score = {}
    for lst in (vector_list, graph_list):
        for rank, key in enumerate(lst, 1):
            score[key] = score.get(key, 0.0) + 1.0 / (RRF_K + rank)
    vec_pos = {key: i for i, key in enumerate(vector_list)}
    return sorted(score, key=lambda key: (-score[key], vec_pos.get(key, 10**9), key))[:DEPTH]


# ---------------------------------------------------------------------------------------------
# Chấm
# ---------------------------------------------------------------------------------------------


def question_metrics(ranked, gold) -> dict:
    first = {}
    for pos, (doc_id, _) in enumerate(ranked[:TOP_K], 1):
        first.setdefault(doc_id, pos)
    found = {k: {d for d in gold if first.get(d, 10**9) <= k} for k in (5, 10)}
    gold_pos = [first[d] for d in gold if d in first]
    return {"recall_all@5": float(len(found[5]) == len(gold)), "recall_all@10": float(len(found[10]) == len(gold)),
            "recall_any@5": float(len(found[5]) > 0), "coverage@5": len(found[5]) / len(gold),
            "mrr@10": 1.0 / min(gold_pos) if gold_pos else 0.0}


def evaluate(ranked_by_method, questions):
    rows = []
    for method in METHODS:
        for q in questions:
            ranked = ranked_by_method[method][q["qid"]]
            m = question_metrics(ranked, q["gold"])
            rows.append({"method": method, "qid": q["qid"], "type": q["type"], "returned": len(ranked),
                         **{k: round(v, 4) for k, v in m.items()}})
    return rows


def summarise(rows):
    out = []
    for method in METHODS:
        for group in ["all"] + TYPES:
            sel = [r for r in rows if r["method"] == method and (group == "all" or r["type"] == group)]
            out.append({"method": method, "group": group, "questions": len(sel),
                        **{m: round(float(np.mean([r[m] for r in sel])), 4) for m in METRICS},
                        "empty_rate": round(sum(1 for r in sel if r["returned"] == 0) / len(sel), 4)})
    return out


def paired(rows):
    by = {(r["method"], r["qid"]): r for r in rows}
    qs = sorted({r["qid"] for r in rows})
    typ = {r["qid"]: r["type"] for r in rows}
    result = {}
    for a, b in COMPARISONS:
        for group in ["all"] + TYPES:
            ids = [q for q in qs if group == "all" or typ[q] == group]
            for metric in ("recall_all@5", "recall_all@10", "recall_any@5"):
                x = np.array([by[(a, q)][metric] for q in ids])
                y = np.array([by[(b, q)][metric] for q in ids])
                lo, hi = ec.paired_bootstrap(x, y)
                result[f"{a}-{b}|{group}|{metric}"] = {
                    "diff": round(float((x - y).mean()), 4), "ci95": [round(lo, 4), round(hi, 4)], "n": len(ids),
                    "a_only": int(((x > y)).sum()), "b_only": int(((y > x)).sum())}
    return result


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
    ap.add_argument("--workers", type=int, default=6, help="số tài liệu nạp graph song song (real)")
    ap.add_argument("--n-per-type", type=int, default=N_PER_TYPE, help="chỉ dùng khi áp luật giảm chi phí đã đăng ký")
    ap.add_argument("--resume-agent", help="tiếp tục lần nạp bị dừng vì lỗi: dùng lại agent này, chỉ nạp các bài chưa có")
    ap.add_argument("--prior-log", help="log của lần nạp trước (cùng với --resume-agent) để cộng token đã tiêu")
    ap.add_argument("--accept-failed", action="store_true", help="chạy tiếp khi vài bài không trích được thực thể (ghi vào run_info)")
    ap.add_argument("--keep-graph", action="store_true", help="không xóa đồ thị của lần chạy khỏi Neo4j")
    args = ap.parse_args()

    docs, questions, chunks, skipped = load(args.n_per_type)
    n_chunks = sum(len(c) for c in chunks.values())
    print(f"{len(questions)} câu hỏi ({args.n_per_type} bridge + {args.n_per_type} comparison), {len(docs)} đoạn văn "
          f"(tài liệu), {sum(len(t) for t in docs.values()):,} ký tự, {n_chunks} đoạn cắt")
    embedder = ec.Embedder(args.embed, pathlib.Path(args.cache))

    if args.embed == "count":
        rank_vector(embedder, questions, chunks)
        emb_cost = embedder.needed_tokens / 1e6 * ec.PRICE_PER_MTOK
        from graph import EXTRACT_SYSTEM_PROMPT
        sys_tokens = embedder.tokens(EXTRACT_SYSTEM_PROMPT)
        prompt = sum(sys_tokens + embedder.tokens(c.text) for cs in chunks.values() for c in cs)
        completion = n_chunks * EST_COMPLETION_PER_CHUNK
        graph_cost = prompt * evg.PRICE_IN + completion * evg.PRICE_OUT
        print(f"\nVECTOR: {len(embedder.needed_texts)} đoạn/câu chưa có trong cache, {embedder.needed_tokens:,} token "
              f"-> ~${emb_cost:.4f}")
        print(f"GRAPH : {n_chunks} lượt gpt-4o-mini, ~{prompt:,} token vào + ~{completion:,} token ra "
              f"-> ~${graph_cost:.4f}")
        total = emb_cost + graph_cost
        print(f"TỔNG ước tính ~${total:.4f} (trần duyệt ${COST_CAP_USD}) -> "
              f"{'TRONG trần' if total <= COST_CAP_USD else 'VƯỢT trần, áp luật giảm chi phí đã đăng ký'}")
        return

    t0 = time.perf_counter()
    ranked = {"vector": rank_vector(embedder, questions, chunks)}
    vec_seconds = round(time.perf_counter() - t0, 1)

    agent_id = args.resume_agent or str(uuid.uuid4())
    token = os.environ.get("AI_SERVICE_TOKEN", "dev-only-ai-service-token")
    graph_stats, graph_seconds, lat = {}, 0.0, {}
    if args.embed == "fake":
        ranked["graph_v1"] = fake_graph(questions, chunks, "v1")
        ranked["graph_v2"] = fake_graph(questions, chunks, "v2")
    else:
        print(f"\nNạp graph (agent {agent_id}) ...")
        t0 = time.perf_counter()
        graph_stats = {}
        todo = docs
        if args.resume_agent:
            # Bài lỗi 502 đã được ai-service dọn (không để lại dữ liệu); bài xong thì đọc lại thống kê từ log lần trước.
            import re
            pat = re.compile(r"\[graph\] (\S+): (\d+) đoạn, (\d+) thực thể, (\d+) quan hệ, (\d+)\+(\d+) token, ([\d.]+)s")
            for line in open(args.prior_log, encoding="utf-8", errors="replace"):
                m = pat.search(line)
                if m and m.group(1) in docs:
                    graph_stats[m.group(1)] = {"chunks": int(m.group(2)), "entities": int(m.group(3)),
                                               "relations": int(m.group(4)), "prompt_tokens": int(m.group(5)),
                                               "completion_tokens": int(m.group(6)), "seconds": float(m.group(7)),
                                               "failed_chunks": 0}
            todo = {d: t for d, t in docs.items() if d not in graph_stats}
            print(f"Tiếp tục: {len(graph_stats)} bài đã nạp (từ log), nạp lại {len(todo)} bài lỗi")
        graph_stats.update(evg.ingest_graph(todo, agent_id, token, workers=args.workers, accept_failed=args.accept_failed))
        graph_seconds = round(time.perf_counter() - t0, 1)
        g_cost = sum(s.get("prompt_tokens", 0) * evg.PRICE_IN + s.get("completion_tokens", 0) * evg.PRICE_OUT
                     for s in graph_stats.values())
        print(f"Nạp graph xong: ${g_cost:.4f}, {graph_seconds}s")
        if g_cost > COST_CAP_USD:
            print(f"!! VƯỢT trần ${COST_CAP_USD}: dừng trước khi truy hồi.")
        for name, ranking in (("graph_v1", "v1"), ("graph_v2", "v2")):
            ranked[name], lat[name] = rank_graph(questions, agent_id, token, ranking)
        if not args.keep_graph:
            evg.cleanup_graph(agent_id)
    ranked["hybrid_rrf"] = {q["qid"]: rrf(ranked["vector"][q["qid"]], ranked["graph_v2"][q["qid"]]) for q in questions}

    rows = evaluate(ranked, questions)
    summary = summarise(rows)
    comparisons = paired(rows)

    g_prompt = sum(s.get("prompt_tokens", 0) for s in graph_stats.values())
    g_completion = sum(s.get("completion_tokens", 0) for s in graph_stats.values())
    g_cost = g_prompt * evg.PRICE_IN + g_completion * evg.PRICE_OUT
    v_cost = embedder.api_tokens / 1e6 * ec.PRICE_PER_MTOK
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = HERE / "results" / f"hotpot-vg-{args.embed}-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "summary.csv", summary)
    write_csv(out / "per_question.csv", rows)
    (out / "paired.json").write_text(json.dumps(comparisons, ensure_ascii=False, indent=2), encoding="utf-8")
    info = {"timestamp": stamp, "mode": args.embed, "chunking": evg.CHUNKING, "depth": DEPTH, "top_k": TOP_K,
            "rrf_k": RRF_K, "questions": len(questions), "docs": len(docs), "chunks": n_chunks,
            "skipped_questions_by_type": skipped, "source_sha256": sha256(PARQUET) if PARQUET.exists() else None,
            "agent_id": agent_id if args.embed == "real" else None,
            "embedding_requests": embedder.calls, "embedding_tokens": embedder.api_tokens,
            "embedding_cost_usd": round(v_cost, 5), "graph_prompt_tokens": g_prompt,
            "graph_completion_tokens": g_completion, "graph_cost_usd": round(g_cost, 5),
            "total_cost_usd": round(v_cost + g_cost, 5), "cost_cap_usd": COST_CAP_USD,
            "vector_seconds": vec_seconds, "graph_ingest_seconds": graph_seconds,
            "graph_entities": sum(s.get("entities", 0) for s in graph_stats.values()),
            "graph_relations": sum(s.get("relations", 0) for s in graph_stats.values()),
            "graph_failed_docs": sorted(d for d, s in graph_stats.items() if "error" in s),
            "graph_failed_chunks": sum(s.get("failed_chunks", 0) for s in graph_stats.values()),
            "graph_query_seconds": {k: {"mean": round(float(np.mean(v)), 4),
                                        "p95": round(float(np.percentile(v, 95)), 4)} for k, v in lat.items()},
            "graph_per_doc": graph_stats,
            "note": "fake = vector và graph giả, KHÔNG phải kết quả" if args.embed == "fake" else ""}
    (out / "run_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n" + f"{'method':11} {'group':11} " + "  ".join(f"{m:>13}" for m in METRICS) + "   empty")
    for s in summary:
        print(f"{s['method']:11} {s['group']:11} " + "  ".join(f"{s[m]:13.3f}" for m in METRICS)
              + f"   {s['empty_rate']:.2f}")
    for key in ("graph_v2-vector|all|recall_all@5", "hybrid_rrf-vector|all|recall_all@5",
                "graph_v2-graph_v1|all|recall_all@5"):
        print(f"{key}: {comparisons[key]}")
    print(f"Chi phí: vector ${v_cost:.4f}, graph ${g_cost:.4f}, tổng ${v_cost + g_cost:.4f} (trần ${COST_CAP_USD})")
    print(f"results -> {out}")


if __name__ == "__main__":
    main()
