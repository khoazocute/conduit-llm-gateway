"""H4 (21/12): rerank có đáng thử không? Đo phần bằng chứng nằm trong top 30 nhưng rơi khỏi ngữ cảnh 5.000 ký tự.

Toàn kho từng bộ TASK-76b (DEV), structure-500, vector và vector + BM25 (RRF, sâu 50). Chỉ đọc cache, 0 USD.
Đây là TRẦN lợi ích của rerank (xếp lại hoàn hảo), không phải lợi ích đạt được.
"""
from __future__ import annotations

from contextlib import closing

import numpy as np

import eval_retrieval_combo as t
from probe_context_offline import bm25, cached, index, read_cache

TOP = 30


def main() -> None:
    out = []
    with closing(read_cache()) as db:
        for name in t.DATASETS:
            docs, qs = t.load(name)
            items = [(d, c) for d, text in docs.items() for c in t.chunk(text, *t.CONFIGS["structure-500"])]
            spans = [(d, c.start_char, c.end_char, len(c.text)) for d, c in items]
            vectors, sparse = cached(db, [c.text for _, c in items]), index([c.text for _, c in items])
            scores = {"vector": [], "rrf": []}
            for q, v in zip(qs, cached(db, [q["question"] for q in qs])):
                dense = np.argsort(-(vectors @ v), kind="stable")[:t.DEPTH].tolist()
                for arm, ranks in (("vector", dense), ("rrf", t.rrf(dense, bm25(sparse, q["question"])))):
                    in_budget = t.budget_recall([spans[i] for i in ranks[:t.MAX_CHUNKS]], q, t.BUDGET)
                    in_top = t.budget_recall([spans[i] for i in ranks[:TOP]], q, 10 ** 9)
                    scores[arm].append((in_budget, in_top))
            for arm, values in scores.items():
                a = np.array(values)
                out.append({"dataset": name, "retrieval": arm, "n": len(a), "recall_5000c": a[:, 0].mean(),
                            "recall_top30": a[:, 1].mean(), "gap": (a[:, 1] - a[:, 0]).mean(),
                            "questions_gaining": int((a[:, 1] > a[:, 0]).sum())})
    print("| Bộ | Truy hồi | n | Recall@5000c | Recall top 30 | Chênh | Số câu có thể được lợi |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for r in out:
        print(f"| {r['dataset']} | {r['retrieval']} | {r['n']} | {r['recall_5000c']:.1%} | {r['recall_top30']:.1%} | "
              f"{r['gap']:.1%} | {r['questions_gaining']} |")


if __name__ == "__main__":
    main()
