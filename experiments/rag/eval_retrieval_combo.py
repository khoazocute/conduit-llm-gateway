"""Tối ưu truy hồi (12/12): cách cắt x cách tìm, trên tập dev TASK-76b. Chỉ đo truy hồi.

Cách tìm: dense (hiện tại), bm25, rrf (dense + BM25, k = 60, mỗi bên 50). BM25 Okapi k1 = 1,2, b = 0,75, IDF tính trên
pool 10 tài liệu (tương đương IDF trong kho của một agent), tách từ \\w+ chữ thường sau chuẩn hóa NFC.
Ngữ cảnh: ngân sách 5.000 ký tự cho mọi cấu hình, để đoạn ngắn và đoạn dài so công bằng.

Luật chọn (ghi ở docs/tasks/2026-12-07/log-hung.md TRƯỚC khi chạy): một cấu hình đạt khi cận dưới KTC 95% của chênh
Evidence Recall@5000c so với fixed-1000 + dense > 0 trên MLQA (chế độ pool) và không (bộ, chế độ) nào kém có ý nghĩa.
Trong các cấu hình đạt, chọn trung bình recall của 6 ô (3 bộ x 2 chế độ) cao nhất.

Chạy: python eval_retrieval_combo.py --mode count   (token embedding chưa có cache, 0 USD)
      python eval_retrieval_combo.py --mode real    (chỉ gọi embedding cho phần thiếu)
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import math
import pathlib
import re
import sys
import unicodedata

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from eval_chunking import PRICE_PER_MTOK, Embedder, chunk, paired_bootstrap, write_csv  # noqa: E402
from eval_chunking_size import budget_recall, params_for  # noqa: E402

DATA = HERE / "data" / "prepared-76b"
DATASETS = ["qasper", "conditionalqa", "mlqa"]
CONFIGS = {
    "fixed-1000": ("fixed", params_for("fixed", 1000)),
    "structure-300": ("structure", params_for("structure", 300)),
    "structure-500": ("structure", params_for("structure", 500)),
    "structure-1000": ("structure", params_for("structure", 1000)),
}
METHODS = ["dense", "bm25", "rrf"]
BASELINE = ("fixed-1000", "dense")
BUDGET, MAX_CHUNKS, DEPTH, RRF_K = 5000, 20, 50, 60
K1, B = 1.2, 0.75
GATE = 0.73
_TOKEN = re.compile(r"\w+")


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(unicodedata.normalize("NFC", text).lower())


def bm25_scores(terms: set[str], docs: list[collections.Counter], lengths: np.ndarray) -> np.ndarray:
    n, avg = len(docs), lengths.mean()
    scores = np.zeros(n)
    for term in terms:
        tf = np.array([d[term] for d in docs], dtype=float)
        df = int((tf > 0).sum())
        if df:
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            scores += idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * lengths / avg))
    return scores


def rrf(first: list[int], second: list[int]) -> list[int]:
    scores: collections.Counter = collections.Counter()
    for ranked in (first[:DEPTH], second[:DEPTH]):
        for rank, item in enumerate(ranked, 1):
            scores[item] += 1 / (RRF_K + rank)
    return [item for item, _ in sorted(scores.items(), key=lambda x: -x[1])]


def load(name: str):
    docs = {}
    for line in open(DATA / name / "docs.jsonl", encoding="utf-8"):
        d = json.loads(line)
        docs[d["doc_id"]] = d["text"]
    return docs, [json.loads(line) for line in open(DATA / name / "questions.jsonl", encoding="utf-8")]


def run(embedder: Embedder, evaluate: bool) -> list[dict]:
    rows = []
    for name in DATASETS:
        docs, questions = load(name)
        q_vecs = embedder([q["question"] for q in questions])
        for cname, (method, params) in CONFIGS.items():
            items = [(d, c) for d, t in docs.items() for c in chunk(t, method, params)]
            vecs = embedder([c.text for _, c in items])
            if not evaluate:
                continue
            # Không gộp cả kho thành một ma trận (máy ít RAM): mỗi câu chỉ gộp các đoạn trong pool của nó.
            meta = [(d, c.start_char, c.end_char, len(c.text)) for d, c in items]
            bags = [collections.Counter(tokens(c.text)) for _, c in items]
            lengths = np.array([sum(b.values()) for b in bags], dtype=float)
            rows_of: dict[str, list[int]] = {}
            for i, (d, _) in enumerate(items):
                rows_of.setdefault(d, []).append(i)
            print(f"{name} {cname}: {len(items)} đoạn", flush=True)
            for q, qv in zip(questions, q_vecs):
                qv = qv / np.linalg.norm(qv)
                terms = set(tokens(q["question"]))
                for mode, doc_ids in (("pool", q["pool"]), ("own", [q["doc_id"]])):
                    cand = [r for d in doc_ids for r in rows_of.get(d, [])]
                    mat = np.vstack([vecs[r] for r in cand]).astype(np.float32)
                    mat /= np.linalg.norm(mat, axis=1, keepdims=True)
                    dist = 1.0 - mat @ qv
                    dense = [cand[i] for i in np.argsort(dist, kind="stable")]
                    sparse = [cand[i] for i in np.argsort(-bm25_scores(terms, [bags[r] for r in cand],
                                                                       lengths[cand]), kind="stable")]
                    ranked = {"dense": dense, "bm25": sparse, "rrf": rrf(dense, sparse)}
                    refused = int(float(dist.min()) > GATE)
                    for m in METHODS:
                        spans = [meta[r] for r in ranked[m][:MAX_CHUNKS]]
                        rows.append({"dataset": name, "qid": q["qid"], "mode": mode, "config": cname, "method": m,
                                     "recall": round(budget_recall(spans, q, BUDGET), 4), "refused": refused})
    return rows


def summarise(rows: list[dict]) -> tuple[list[dict], dict]:
    grid = collections.defaultdict(dict)
    for r in rows:
        grid[(r["config"], r["method"], r["dataset"], r["mode"])][r["qid"]] = r
    cells = [(d, m) for d in DATASETS for m in ("pool", "own")]
    table, verdicts = [], {}
    for cname in CONFIGS:
        for method in METHODS:
            means, worse, mlqa_up = [], [], False
            for dataset, mode in cells:
                cur, base = grid[(cname, method, dataset, mode)], grid[(*BASELINE, dataset, mode)]
                keys = sorted(base)
                x, b = np.array([cur[k]["recall"] for k in keys]), np.array([base[k]["recall"] for k in keys])
                lo, hi = paired_bootstrap(x, b)
                means.append(float(x.mean()))
                if hi < 0:
                    worse.append(f"{dataset}/{mode}")
                if dataset == "mlqa" and mode == "pool":
                    mlqa_up = lo > 0
                table.append({"config": cname, "method": method, "dataset": dataset, "mode": mode,
                              "recall": round(float(x.mean()), 4), "diff": round(float((x - b).mean()), 4),
                              "ci_low": round(lo, 4), "ci_high": round(hi, 4),
                              "false_refusal": round(float(np.mean([cur[k]["refused"] for k in keys])), 4)})
            verdicts[f"{cname}+{method}"] = {"mean_recall": round(float(np.mean(means)), 4), "worse_in": worse,
                                             "qualified": bool(mlqa_up and not worse)}
    passed = [k for k, v in verdicts.items() if v["qualified"]]
    winner = max(passed, key=lambda k: verdicts[k]["mean_recall"]) if passed else "+".join(BASELINE)
    return table, {"winner": winner, "qualified": passed, "verdicts": verdicts}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["count", "real"], required=True)
    ap.add_argument("--cache", default=str(HERE / "cache" / "embeddings.sqlite"))
    ap.add_argument("--out")
    args = ap.parse_args()
    embedder = Embedder(args.mode, pathlib.Path(args.cache))
    rows = run(embedder, evaluate=args.mode == "real")
    if args.mode == "count":
        print(json.dumps({"uncached_texts": len(embedder.needed_texts), "uncached_tokens": embedder.needed_tokens,
                          "estimated_cost_usd": round(embedder.needed_tokens / 1e6 * PRICE_PER_MTOK, 5)}, indent=2))
        return
    table, decision = summarise(rows)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = pathlib.Path(args.out) if args.out else HERE / "results" / f"retrieval-combo-dev-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "summary.csv", table)
    write_csv(out / "per_question.csv", rows)
    (out / "decision.json").write_text(json.dumps(decision, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"api_tokens={embedder.api_tokens}")
    print(json.dumps(decision, ensure_ascii=False, indent=1))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
