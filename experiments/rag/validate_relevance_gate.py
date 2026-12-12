"""A1 (P0, 12/12): xác nhận cổng từ chối top-1 trên tập test, chỉ đo truy hồi.

Đăng ký trước: docs/tasks/2026-12-07/log-hung.md, mục "12/12 - Đăng ký trước: cổng từ chối top-1".
So hai cách dùng ngưỡng cosine của module filter_relevance, trên đúng top 5 đoạn như sản phẩm:
  - chunk<t>: lọc TỪNG đoạn (hành vi hiện tại với t = 0,67);
  - gate<t>:  ngưỡng chỉ quyết định từ chối; có ít nhất một đoạn qua thì giữ đủ top 5.

Chạy: python validate_relevance_gate.py --mode count   (đếm token embedding chưa có cache, 0 USD)
      python validate_relevance_gate.py --mode real    (chỉ gọi embedding)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from eval_chunking import PRICE_PER_MTOK, Embedder, chunk, paired_bootstrap, write_csv  # noqa: E402
from eval_chunking_size import budget_recall, params_for  # noqa: E402

TEST = HERE / "data" / "prepared-83"
DEV = HERE / "data" / "prepared-76b"
TOP_K = 5                                  # RagConfigOptions.TOP_K_DEFAULT
STRATEGIES = {                             # tên: (ngưỡng, chỉ làm cổng)
    "none": (None, False),
    "chunk0.67": (0.67, False),
    "gate0.67": (0.67, True),
    "chunk0.73": (0.73, False),
    "gate0.73": (0.73, True),
}
CURRENT, CANDIDATE = "chunk0.67", "gate0.73"
MIN_OFF_TOPIC_REJECTION = 0.97
CHUNKINGS = {"fixed-1000": ("fixed", 1000), "structure-500": ("structure", 500)}
CHUNKING = ["fixed-1000"]                  # đổi bằng --chunking
BUDGET: list[int | None] = [None]          # --budget: lấy đoạn theo ngân sách ký tự thay cho top 5


def apply_filter(distances: list[float], threshold: float | None, gate_only: bool) -> list[int]:
    """Chỉ số các đoạn được giữ. Giống RagPipeline.filterRelevance cho kho vector."""
    if threshold is None:
        return list(range(len(distances)))
    passed = [i for i, d in enumerate(distances) if d <= threshold]
    if gate_only:
        return list(range(len(distances))) if passed else []
    return passed


def load(base: pathlib.Path, name: str):
    docs = {}
    for line in open(base / name / "docs.jsonl", encoding="utf-8"):
        d = json.loads(line)
        docs[d["doc_id"]] = d["text"]
    return docs, [json.loads(line) for line in open(base / name / "questions.jsonl", encoding="utf-8")]


class Index:
    def __init__(self, base: pathlib.Path, name: str, embedder: Embedder):
        self.docs, self.questions = load(base, name)
        method, size = CHUNKINGS[CHUNKING[0]]
        items = [(d, c) for d, t in self.docs.items() for c in chunk(t, method, params_for(method, size))]
        mat = np.vstack(embedder([c.text for _, c in items])).astype(np.float32)
        self.mat = mat / np.linalg.norm(mat, axis=1, keepdims=True)
        self.meta = [(d, c.start_char, c.end_char, len(c.text)) for d, c in items]
        self.rows_of: dict[str, list[int]] = {}
        for i, (d, _) in enumerate(items):
            self.rows_of.setdefault(d, []).append(i)
        self.q_vecs = [v / np.linalg.norm(v) for v in embedder([q["question"] for q in self.questions])]

    def top(self, qv: np.ndarray, doc_ids: list[str], k: int = TOP_K):
        """(meta, khoảng cách cosine) của k đoạn gần nhất trong các tài liệu cho trước."""
        rows = [r for d in doc_ids for r in self.rows_of.get(d, [])]
        dist = 1.0 - self.mat[rows] @ qv
        order = np.argsort(dist, kind="stable")[:k if BUDGET[0] is None else 20]
        if BUDGET[0] is not None:             # quy tắc 76b: luôn lấy đoạn đầu, dừng khi đoạn kế làm vượt ngân sách
            total, n = 0, 0
            for i in order:
                if n and total + self.meta[rows[i]][3] > BUDGET[0]:
                    break
                total += self.meta[rows[i]][3]
                n += 1
            order = order[:n]
        return [self.meta[rows[i]] for i in order], [float(dist[i]) for i in order]


def disjoint_pool(questions: list[dict], i: int) -> list[str] | None:
    own = set(questions[i]["pool"])
    for step in range(1, len(questions)):
        other = questions[(i + step) % len(questions)]["pool"]
        if not own & set(other):
            return other
    return None


def evaluate(test: dict, unanswerable: Index, dev_cqa: Index, dev_docs: dict[str, set]) -> tuple[list[dict], dict]:
    rows = []
    for name, ix in test.items():
        for q, qv in zip(ix.questions, ix.q_vecs):
            for mode, doc_ids in (("pool", q["pool"]), ("own", [q["doc_id"]])):
                meta, dist = ix.top(qv, doc_ids)
                for s, (thr, gate) in STRATEGIES.items():
                    kept = [meta[i] for i in apply_filter(dist, thr, gate)]
                    rows.append({"kind": "answerable", "dataset": name, "qid": q["qid"], "mode": mode, "strategy": s,
                                 "doc_in_dev": q["doc_id"] in dev_docs[name], "top1": round(dist[0], 5),
                                 "kept": len(kept), "refused": int(not kept),
                                 "recall": round(budget_recall(kept, q, 10 ** 9), 4) if kept else 0.0})

    off = {"cross_language": [("qasper", test["mlqa"]), ("mlqa", test["qasper"])],
           "same_language": [("qasper", dev_cqa)]}
    for level, pairs in off.items():
        for name, other in pairs:
            ix = test[name]
            for i, (q, qv) in enumerate(zip(ix.questions, ix.q_vecs)):
                _, dist = other.top(qv, other.questions[i % len(other.questions)]["pool"])
                rows.append({"kind": level, "dataset": name, "qid": q["qid"], "top1": round(dist[0], 5)})
    for name, ix in test.items():
        for i, (q, qv) in enumerate(zip(ix.questions, ix.q_vecs)):
            pool = disjoint_pool(ix.questions, i)
            if pool:
                _, dist = ix.top(qv, pool)
                rows.append({"kind": "same_dataset", "dataset": name, "qid": q["qid"], "top1": round(dist[0], 5)})
    for q, qv in zip(unanswerable.questions, unanswerable.q_vecs):
        for mode, doc_ids in (("pool", q["pool"]), ("own", [q["doc_id"]])):
            _, dist = unanswerable.top(qv, doc_ids)
            rows.append({"kind": "unanswerable", "dataset": "qasper_unanswerable", "qid": q["qid"], "mode": mode,
                         "top1": round(dist[0], 5)})
    return rows, summarise(rows)


def summarise(rows: list[dict]) -> dict:
    mean = lambda v: round(float(np.mean(v)), 4) if len(v) else None  # noqa: E731
    answerable = [r for r in rows if r["kind"] == "answerable"]
    out: dict = {"recall_at_top5": {}, "false_refusal": {}, "off_topic_rejection": {}, "unanswerable_rejection": {},
                 "paired_vs_current": {}, "subset_docs_not_in_dev": {}}
    for name in ("qasper", "mlqa"):
        for mode in ("pool", "own"):
            sel = [r for r in answerable if r["dataset"] == name and r["mode"] == mode]
            tag = f"{name}/{mode}"
            by = {s: [r for r in sel if r["strategy"] == s] for s in STRATEGIES}
            out["recall_at_top5"][tag] = {s: mean([r["recall"] for r in v]) for s, v in by.items()}
            out["false_refusal"][tag] = {s: mean([r["refused"] for r in v]) for s, v in by.items()}
            base = np.array([r["recall"] for r in by[CURRENT]])
            diffs = {}
            for s in STRATEGIES:
                if s == CURRENT:
                    continue
                x = np.array([r["recall"] for r in by[s]])
                lo, hi = paired_bootstrap(x, base)
                diffs[s] = {"diff": round(float((x - base).mean()), 4), "ci95": [round(lo, 4), round(hi, 4)]}
            out["paired_vs_current"][tag] = diffs
            fresh = {s: [r for r in v if not r["doc_in_dev"]] for s, v in by.items()}
            out["subset_docs_not_in_dev"][tag] = {
                "n": len(fresh[CURRENT]),
                "recall": {s: mean([r["recall"] for r in v]) for s, v in fresh.items()},
                "false_refusal": {s: mean([r["refused"] for r in v]) for s, v in fresh.items()}}
    for thr in (0.67, 0.73):
        for level in ("cross_language", "same_language", "same_dataset"):
            v = [r["top1"] > thr for r in rows if r["kind"] == level]
            out["off_topic_rejection"].setdefault(str(thr), {})[level] = {"n": len(v), "rejected": mean(v)}
        for mode in ("pool", "own"):
            v = [r["top1"] > thr for r in rows if r["kind"] == "unanswerable" and r["mode"] == mode]
            out["unanswerable_rejection"].setdefault(str(thr), {})[mode] = {"n": len(v), "rejected": mean(v)}
    off73 = out["off_topic_rejection"]["0.73"]
    mlqa = out["paired_vs_current"]["mlqa/own"][CANDIDATE]
    out["rule_1_off_topic_ge_97"] = all(off73[k]["rejected"] >= MIN_OFF_TOPIC_REJECTION
                                        for k in ("cross_language", "same_language"))
    out["rule_3_mlqa_own_recall_up"] = mlqa["ci95"][0] > 0
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["fake", "count", "real"], required=True)
    ap.add_argument("--cache", default=str(HERE / "cache" / "embeddings.sqlite"))
    ap.add_argument("--out")
    ap.add_argument("--chunking", choices=list(CHUNKINGS), default="fixed-1000")
    ap.add_argument("--budget", type=int, help="ngân sách ký tự ngữ cảnh thay cho top 5")
    args = ap.parse_args()
    CHUNKING[0], BUDGET[0] = args.chunking, args.budget
    embedder = Embedder(args.mode, pathlib.Path(args.cache))
    test = {n: Index(TEST, n, embedder) for n in ("qasper", "mlqa")}
    unanswerable = Index(TEST, "qasper_unanswerable", embedder)
    dev_cqa = Index(DEV, "conditionalqa", embedder)
    dev_docs = {n: set(load(DEV, n)[0]) for n in ("qasper", "mlqa")}

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = pathlib.Path(args.out) if args.out else HERE / "results" / f"relevance-gate-{args.mode}-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    if args.mode == "count":
        need = embedder.needed_tokens
        info = {"uncached_texts": len(embedder.needed_texts), "uncached_tokens": need,
                "estimated_cost_usd": round(need / 1e6 * PRICE_PER_MTOK, 4)}
        (out / "count.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
        print(json.dumps(info, indent=2))
        print(f"-> {out}")
        return
    rows, summary = evaluate(test, unanswerable, dev_cqa, dev_docs)
    summary["_run"] = {"mode": args.mode, "top_k": TOP_K, "chunking": CHUNKING[0], "budget_chars": BUDGET[0], "api_tokens": embedder.api_tokens,
                       "cost_usd": round(embedder.api_tokens / 1e6 * PRICE_PER_MTOK, 5)}
    write_csv(out / "per_question.csv", rows)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
