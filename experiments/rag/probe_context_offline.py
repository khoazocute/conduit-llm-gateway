"""Chẩn đoán trên dev cũ TASK-76b và TASK-83. Chỉ đọc cache, không gọi API.

Chạy từ thư mục gốc bằng experiments/rag/.venv/Scripts/python.exe
experiments/rag/probe_context_offline.py. Dùng --mode count để dự toán.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import sqlite3
import statistics
from contextlib import closing

import numpy as np

import eval_retrieval_combo as t


def cached(db, texts):
    rows = []
    for text in texts:
        row = db.execute("SELECT vec FROM emb WHERE key=?", (t.Embedder.key(text),)).fetchone()
        if row is None:
            raise RuntimeError("Thiếu vector trong cache. Dừng, không gọi API.")
        rows.append(np.frombuffer(row[0], np.float32))
    mat = np.stack(rows)
    return mat / np.linalg.norm(mat, axis=1, keepdims=True)


def index(texts):
    postings = collections.defaultdict(list)
    lengths = []
    for i, text in enumerate(texts):
        terms = t.tokens(text)
        lengths.append(len(terms))
        for word, freq in collections.Counter(terms).items():
            postings[word].append((i, freq))
    norm = t.K1 * (1 - t.B + t.B * np.asarray(lengths) / np.mean(lengths))
    return postings, norm


def bm25(idx, question):
    """BM25 Okapi như eval_retrieval_combo, dùng postings và bỏ các đoạn điểm 0."""
    postings, norm = idx
    scores = np.zeros(len(norm))
    for term in sorted(set(t.tokens(question))):
        hits = postings.get(term)
        if hits:
            ids, tf = np.array(hits).T
            idf = np.log(1 + (len(norm) - len(ids) + .5) / (len(ids) + .5))
            scores[ids] += idf * tf * (t.K1 + 1) / (tf + norm[ids])
    ids = np.flatnonzero(scores > 0)
    return ids[np.argsort(-scores[ids], kind="stable")[:t.DEPTH]].tolist()


def prefixed(name, doc_id, chunk):
    title = doc_id if name == "mlqa" else " > ".join(chunk.metadata["heading_path"])
    return title + "\n" + chunk.text


def evaluate(db, name, docs, qs, items):
    spans = [(d, c.start_char, c.end_char, len(c.text)) for d, c in items]
    texts = [c.text for _, c in items]
    plain = index(texts)
    context = index(prefixed(name, d, c) for d, c in items)
    vectors = cached(db, texts)
    queries = cached(db, [q["question"] for q in qs])
    by_doc = collections.defaultdict(list)
    for i, (d, _) in enumerate(items):
        by_doc[d].append(i)
    if name == "conditionalqa":
        raw = t.HERE / "data/raw/conditionalqa/dev.json"
        scenarios = {q["id"]: q["scenario"] for q in json.loads(raw.read_text(encoding="utf8"))}
        lengths = [len(scenarios[q["qid"]] + " " + q["question"]) for q in qs]
        print("scenario + question > 500", sum(n > 500 for n in lengths), "max", max(lengths))

    recalls = collections.defaultdict(list)
    for q, v in zip(qs, queries):
        sims = vectors @ v
        dense = np.argsort(-sims, kind="stable")[:t.DEPTH].tolist()
        sparse = bm25(plain, q["question"])
        pref = bm25(context, q["question"])
        arms = {"dense": dense, "bm25": sparse, "bm25_ctx": pref,
                "rrf": t.rrf(dense, sparse), "rrf_ctx": t.rrf(dense, pref)}
        if name == "qasper":
            # Chỉ để chẩn đoán. Hai nhánh này dùng tên bài chuẩn, nhánh cuối biết hẳn mã bài.
            query = docs[q["doc_id"]].splitlines()[0].lstrip("# ") + " " + q["question"]
            arms["title_plain"] = bm25(plain, query)
            arms["title_ctx"] = bm25(context, query)
            arms["known_doc_dense"] = sorted(by_doc[q["doc_id"]], key=lambda i: -sims[i])
        if name == "conditionalqa":
            query = scenarios[q["qid"]] + " " + q["question"]
            arms["scenario_plain"] = bm25(plain, query)
            arms["scenario_ctx"] = bm25(context, query)
        for arm, ranks in arms.items():
            picked = [spans[i] for i in ranks[:t.MAX_CHUNKS]]
            recalls[arm].append(t.budget_recall(picked, q, t.BUDGET))

    means = {arm: np.array(values) for arm, values in recalls.items()}
    print({k: round(float(v.mean()), 5) for k, v in means.items()})
    for a, b in [("rrf_ctx", "rrf"), ("bm25_ctx", "bm25"), ("rrf_ctx", "dense"),
                 ("rrf", "dense"), ("title_ctx", "title_plain"), ("scenario_ctx", "bm25_ctx")]:
        if a in means:
            delta = means[a] - means[b]
            ci = t.paired_bootstrap(means[a], means[b])
            print(a, "-", b, round(float(delta.mean()), 5), "CI95", tuple(round(v, 5) for v in ci))


def rescore(db):
    import eval_rag_e2e as e

    path = t.HERE / "results/rag-e2e-real-task83-20261212-230651/per_question.csv"
    with path.open(encoding="utf8", newline="") as fh:
        rows = {(r["dataset"], r["qid"]): r for r in csv.DictReader(fh) if r["config"] == "structure-500"}
    for name in ("qasper", "mlqa"):
        docs, qs = e.load(name)
        scores = []
        refusals = []
        for q in qs:
            r = rows[name, q["qid"]]
            p = e.normalize_answer(r["answer"]).split()
            gold = [e.normalize_answer(a).split() for a in q["answers"]]
            recall = max((sum((collections.Counter(p) & collections.Counter(g)).values()) / len(g)
                          for g in gold if g), default=0)
            match = any(g and " " + " ".join(g) + " " in " " + " ".join(p) + " " for g in gold)
            scores.append((recall, int(match), float(r["f1"]), int(r["refused"] == "True")))
            if r["refused"] == "True" and float(r["ctx_recall"]) == 1:
                refusals.append(q)
        for label, subset in [("all", scores), ("non-refusal", [s for s in scores if not s[3]])]:
            print(name, label, len(subset), "AR, Gold, F1, refused",
                  [round(statistics.mean(v), 5) for v in zip(*subset)])
        print("refused with full recall", len(refusals))

        if name == "mlqa":
            replay_mlqa(db, docs, qs, rows, e)


def replay_mlqa(db, docs, qs, rows, e):
    # Dựng lại 200 ngữ cảnh MLQA theo cách xếp hạng và pool của TASK-83.
    items = [(d, c) for d, txt in docs.items() for c in t.chunk(txt, *e.CONFIGS["structure-500"])]
    vecs = cached(db, [c.text for _, c in items])
    by_doc = collections.defaultdict(list)
    for i, (d, _) in enumerate(items):
        by_doc[d].append(i)
    ranks = []
    for q, v in zip(qs, cached(db, [q["question"] for q in qs])):
        ids = [i for d in q["pool"] for i in by_doc[d]]
        order = np.argsort(-(vecs[ids] @ v), kind="stable")
        picked = e.select([{"len": len(items[ids[i]][1].text), "item": items[ids[i]]} for i in order], e.BUDGET)
        chunks = [p["item"] for p in picked]
        spans = [(d, c.start_char, c.end_char, len(c.text)) for d, c in chunks]
        r = rows["mlqa", q["qid"]]
        if (len(picked) != int(r["n_chunks"]) or sum(p["len"] for p in picked) != int(r["context_chars"])
                or round(t.budget_recall(spans, q, e.BUDGET), 4) != float(r["ctx_recall"])):
            raise ValueError(f"Không khớp TASK-83 {q['qid']}")
        if r["refused"] == "True" and float(r["ctx_recall"]) == 1:
            ranks.append(next((i for i, (d, c) in enumerate(chunks, 1) if d == q["doc_id"]
                               and any(c.start_char <= ev["start"] and c.end_char >= ev["end"]
                                       for ev in q["evidence"])
                               and any(g and g in c.text for g in q["answers"])), None))
    print("MLQA full evidence + literal answer, top 3 / any / refusals",
          sum(i is not None and i <= 3 for i in ranks), sum(i is not None for i in ranks), len(ranks))


def estimate(name, docs, items):
    import tiktoken
    from unittest.mock import patch

    with patch("tiktoken.load.read_file", side_effect=RuntimeError("Thiếu cache tiktoken, dừng offline.")):
        emb = tiktoken.get_encoding("cl100k_base")
        llm = tiktoken.get_encoding("o200k_base")
    doc_size = {d: len(llm.encode_ordinary(text)) for d, text in docs.items()}
    raw = prefix = prompt = 0
    for d, c in items:
        raw += len(emb.encode_ordinary(c.text))
        prefix += len(emb.encode_ordinary(prefixed(name, d, c)))
        prompt += doc_size[d] + len(llm.encode_ordinary(c.text)) + 50
    out = 100 * len(items)
    print("embedding tokens raw / with prefix / USD with prefix", raw, prefix, prefix * .02 / 1e6)
    print("hypothetical gpt-4o-mini calls / input / output / USD without caching",
          len(items), prompt, out, (prompt * .15 + out * .60) / 1e6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["offline", "count"], default="offline")
    mode = parser.parse_args().mode
    for name in t.DATASETS:
        docs, qs = t.load(name)
        items = [(d, c) for d, text in docs.items() for c in t.chunk(text, *t.CONFIGS["structure-500"])]
        print(name, len(docs), len(qs), len(items), flush=True)
        if mode == "count":
            estimate(name, docs, items)
        else:
            with closing(read_cache()) as db:
                evaluate(db, name, docs, qs, items)
    if mode == "offline":
        with closing(read_cache()) as db:
            rescore(db)


def read_cache():
    path = t.HERE / "cache/embeddings.sqlite"
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)


if __name__ == "__main__":
    main()
