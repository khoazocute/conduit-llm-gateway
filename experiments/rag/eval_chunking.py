"""TASK-76: đánh giá 4 cách chunking theo BẢN ĐĂNG KÝ TRƯỚC (log-khoa.md, commit f870a43).

Đọc dữ liệu đã chuẩn bị (prepare_data.py) -> cắt mọi tài liệu bằng từng cấu hình -> embedding đoạn và câu hỏi
-> với mỗi câu hỏi, tìm top-k trong đoạn của 10 tài liệu (agent mô phỏng), quét toàn bộ, cosine -> chỉ số.

Chế độ embedding (--embed):
  count  KHÔNG gọi API: đếm token cần embedding (tiktoken, cl100k_base) và ước tính chi phí. Chạy trước để xin duyệt.
  fake   KHÔNG gọi API: vector giả cố định theo nội dung, để kiểm logic script. Số liệu vô nghĩa.
  real   Gọi `text-embedding-3-small` QUA LITELLM (CLAUDE.md mục 5). Cache theo nội dung (sqlite) nên chạy lại /
         lỗi giữa chừng không tốn phí lần 2. Request lỗi (sau 2 lần thử lại) -> dừng ngay, giữ cache.

Chỉ số (đúng định nghĩa đã đăng ký):
  - Đoạn LIÊN QUAN tới một bằng chứng: cùng tài liệu và chứa >= 50% số ký tự của bằng chứng.
  - Recall@k: tỉ lệ bằng chứng có ít nhất 1 đoạn liên quan trong top-k (k = 1, 3, 5, 10). Chỉ số chính: Recall@5.
  - MRR@10: 1 / thứ hạng của đoạn liên quan đầu tiên (0 nếu không có trong top-10).
  - nDCG@10: liên quan nhị phân, IDCG theo số đoạn liên quan thật.
  - Recall@5000c: recall khi lấy đoạn theo thứ hạng tới khi tổng >= 5.000 ký tự.
  - Độ trễ truy hồi: thời gian chấm điểm + xếp hạng trên đoạn của agent (numpy), không gồm embedding câu hỏi.

Ví dụ:
  experiments/rag/.venv/Scripts/python -I experiments/rag/eval_chunking.py --embed count
  experiments/rag/.venv/Scripts/python -I experiments/rag/eval_chunking.py --embed fake --datasets qasper
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import os
import pathlib
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "ai-service"))
from chunking import chunk  # noqa: E402

MODEL = "text-embedding-3-small"
DIM = 1536
PRICE_PER_MTOK = 0.02  # USD / 1 triệu token, text-embedding-3-small
SEED = 42
KS = (1, 3, 5, 10)
BUDGET_CHARS = 5000
RELEVANT_FRACTION = 0.5

# Cấu hình KHÓA trong bản đăng ký. main = so chính (luật chọn chỉ dùng nhóm này); extra = chạy phụ.
CONFIGS = {
    "fixed": ("fixed", {"size": 1000, "overlap": 0}, "main"),
    "recursive": ("recursive", {"size": 1000, "overlap": 0}, "main"),
    "structure": ("structure", {"size": 1000, "overlap": 0, "min_size": 200}, "main"),
    "semantic": ("semantic", {"breakpoint_percentile": 90, "buffer": 1, "min_size": 200, "max_size": 1000}, "main"),
    "fixed_ov150": ("fixed", {"size": 1000, "overlap": 150}, "extra"),
    "recursive_ov150": ("recursive", {"size": 1000, "overlap": 150}, "extra"),
    "semantic_p95": ("semantic", {"breakpoint_percentile": 95, "buffer": 1, "min_size": 200, "max_size": 1000}, "extra"),
}
SIMPLICITY = ["fixed", "recursive", "structure", "semantic"]  # luật 2: hòa thì chọn cách đứng trước
DATASETS = ["qasper", "conditionalqa", "nq", "mlqa"]  # mlqa thay viquad: đăng ký bổ sung 02/12 (log-khoa.md)


# ---------------------------------------------------------------------------------------------
# Embedding
# ---------------------------------------------------------------------------------------------


class Embedder:
    def __init__(self, mode: str, cache_path: pathlib.Path):
        self.mode = mode
        self.calls = 0
        self.api_tokens = 0          # token nhà cung cấp tính (usage.prompt_tokens), chế độ real
        self.needed_tokens = 0       # token cần gọi API (chưa có trong cache), chế độ count
        self.needed_texts: set[str] = set()
        self._enc = None
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        # Bước chấm của eval_rag_e2e gọi từ nhiều luồng: một kết nối, dùng tuần tự dưới khóa.
        self.db = sqlite3.connect(cache_path, check_same_thread=False)
        self.lock = threading.Lock()
        self.db.execute("CREATE TABLE IF NOT EXISTS emb (key TEXT PRIMARY KEY, vec BLOB NOT NULL)")

    @staticmethod
    def key(text: str) -> str:
        return hashlib.sha256(f"{MODEL}\0{text}".encode()).hexdigest()

    def tokens(self, text: str) -> int:
        if self._enc is None:
            import tiktoken
            self._enc = tiktoken.get_encoding("cl100k_base")
        return len(self._enc.encode(text, disallowed_special=()))

    def _cached(self, keys):
        found = {}
        for i in range(0, len(keys), 500):
            part = keys[i:i + 500]
            q = f"SELECT key, vec FROM emb WHERE key IN ({','.join('?' * len(part))})"
            found.update({k: np.frombuffer(v, dtype=np.float32) for k, v in self.db.execute(q, part)})
        return found

    @staticmethod
    def _fake(text: str) -> np.ndarray:
        rng = np.random.default_rng(int(hashlib.sha256(text.encode()).hexdigest()[:16], 16))
        v = rng.standard_normal(DIM).astype(np.float32)
        return v / np.linalg.norm(v)

    def __call__(self, texts: list[str]) -> list[np.ndarray]:
        with self.lock:
            return self._embed(texts)

    def _embed(self, texts: list[str]) -> list[np.ndarray]:
        if self.mode == "fake":
            return [self._fake(t) for t in texts]
        keys = [self.key(t) for t in texts]
        found = self._cached(keys)
        missing = [(k, t) for k, t in dict(zip(keys, texts)).items() if k not in found]
        if self.mode == "count":
            for k, t in missing:
                if t not in self.needed_texts:
                    self.needed_texts.add(t)
                    self.needed_tokens += self.tokens(t)
            return [found.get(k, self._fake(t)) for k, t in zip(keys, texts)]
        if missing:
            self._fetch(missing, found)
        return [found[k] for k in keys]

    def _fetch(self, missing, found):
        """Chia lô <= 2.048 đầu vào, <= 150.000 token tiktoken và <= 600.000 byte UTF-8. Giới hạn API là 300.000
        token mỗi request, nhưng OpenAI kiểm bằng ước lượng `byte / 4` trước khi xử lý (02/12: lô 249.885 token
        tiktoken = 1.217.724 byte bị báo "Requested 304431 tokens") -> giới hạn cả hai cách đếm, chừa biên gấp đôi."""
        batch, batch_tokens, batch_bytes = [], 0, 0
        for k, t in missing:
            n, b = self.tokens(t), len(t.encode("utf-8"))
            if batch and (len(batch) >= 2048 or batch_tokens + n > 150_000 or batch_bytes + b > 600_000):
                self._request(batch, found)
                batch, batch_tokens, batch_bytes = [], 0, 0
            batch.append((k, t))
            batch_tokens += n
            batch_bytes += b
        if batch:
            self._request(batch, found)

    def _request(self, batch, found):
        base = os.environ.get("LITELLM_BASE_URL", "http://localhost:4000/v1").rstrip("/")
        key = os.environ.get("LITELLM_MASTER_KEY")
        if not key:
            sys.exit("LITELLM_MASTER_KEY is not set")
        body = json.dumps({"model": MODEL, "input": [t for _, t in batch]}).encode()
        for attempt in range(3):
            req = urllib.request.Request(f"{base}/embeddings", data=body, method="POST",
                                         headers={"Content-Type": "application/json",
                                                  "Authorization": f"Bearer {key}"})
            try:
                with urllib.request.urlopen(req, timeout=180) as resp:
                    payload = json.loads(resp.read())
                break
            # ConnectionError gom http.client.RemoteDisconnected (LiteLLM dong ket noi giua chung, 09/12).
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                if isinstance(exc, urllib.error.HTTPError) and 400 <= exc.code < 500 and exc.code != 429:
                    # Lỗi phía yêu cầu (vd. quá 300.000 token): thử lại cũng vậy -> dừng ngay.
                    sys.exit(f"Embedding request rejected (HTTP {exc.code}: {exc.read()[:300]!r}); stopping. "
                             f"Cache kept: {self.calls} successful requests so far.")
                if attempt == 2:
                    sys.exit(f"Embedding request failed 3 times ({type(exc).__name__}: {exc}); stopping. "
                             f"Cache kept: {self.calls} successful requests so far.")
                time.sleep(2 * (attempt + 1))
        self.calls += 1
        self.api_tokens += (payload.get("usage") or {}).get("prompt_tokens") or 0
        data = sorted(payload["data"], key=lambda d: d["index"])
        if len(data) != len(batch):
            sys.exit(f"Expected {len(batch)} embeddings, got {len(data)}; stopping.")
        rows = []
        for (k, _), d in zip(batch, data):
            v = np.asarray(d["embedding"], dtype=np.float32)
            if v.shape != (DIM,):
                sys.exit(f"Unexpected embedding shape {v.shape}; stopping.")
            found[k] = v
            rows.append((k, v.tobytes()))
        self.db.executemany("INSERT OR REPLACE INTO emb (key, vec) VALUES (?, ?)", rows)
        self.db.commit()  # lưu ngay: lỗi lượt sau không mất lượt trước
        print(f"    [api] request {self.calls}: {len(batch)} inputs, total tokens so far {self.api_tokens:,}")


# ---------------------------------------------------------------------------------------------
# Chỉ số
# ---------------------------------------------------------------------------------------------


def relevant_to(chunk_span, ev) -> bool:
    s, e = chunk_span
    overlap = max(0, min(e, ev["end"]) - max(s, ev["start"]))
    return overlap >= RELEVANT_FRACTION * (ev["end"] - ev["start"])


def question_metrics(ranked, q) -> dict:
    """ranked: list (doc_id, start, end, length) theo thứ tự điểm giảm dần."""
    evs = q["evidence"]
    hit_rank = {}  # bằng chứng i -> thứ hạng (1-based) của đoạn liên quan đầu tiên
    rel_flags = []
    for rank, (doc_id, s, e, _) in enumerate(ranked, start=1):
        rel_any = False
        if doc_id == q["doc_id"]:
            for i, ev in enumerate(evs):
                if relevant_to((s, e), ev):
                    rel_any = True
                    hit_rank.setdefault(i, rank)
        rel_flags.append(rel_any)
    m = {f"recall@{k}": sum(1 for r in hit_rank.values() if r <= k) / len(evs) for k in KS}
    first = next((i for i, f in enumerate(rel_flags[:10], start=1) if f), None)
    m["mrr@10"] = 1.0 / first if first else 0.0
    dcg = sum(1.0 / math.log2(i + 1) for i, f in enumerate(rel_flags[:10], start=1) if f)
    n_rel = sum(rel_flags)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, min(n_rel, 10) + 1))
    m["ndcg@10"] = dcg / idcg if idcg else 0.0
    total, covered = 0, set()
    for (doc_id, s, e, length), _f in zip(ranked, rel_flags):
        if total >= BUDGET_CHARS:
            break
        total += length
        if doc_id == q["doc_id"]:
            covered |= {i for i, ev in enumerate(evs) if relevant_to((s, e), ev)}
    m[f"recall@{BUDGET_CHARS}c"] = len(covered) / len(evs)
    return m


def paired_bootstrap(a: np.ndarray, b: np.ndarray, n: int = 10_000, seed: int = SEED) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    d = a - b
    idx = rng.integers(0, len(d), size=(n, len(d)))
    means = d[idx].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


# ---------------------------------------------------------------------------------------------
# Chạy
# ---------------------------------------------------------------------------------------------


def load(name):
    base = HERE / "data" / "prepared" / name
    docs = {json.loads(l)["doc_id"]: json.loads(l)["text"] for l in open(base / "docs.jsonl", encoding="utf-8")}
    questions = [json.loads(l) for l in open(base / "questions.jsonl", encoding="utf-8")]
    return docs, questions


def run_dataset(name, embedder, configs, per_question, summary):
    docs, questions = load(name)
    print(f"\n== {name}: {len(questions)} câu hỏi, {len(docs)} tài liệu")
    q_vecs = embedder([q["question"] for q in questions])
    scores_by_config = {}
    for cname in configs:
        method, params, group = CONFIGS[cname]
        if method == "semantic" and embedder.mode == "real":
            # Gom cửa sổ câu của MỌI tài liệu rồi embedding theo lô lớn (cache), thay vì 1 request mỗi tài liệu.
            # Cửa sổ chỉ phụ thuộc cách tách câu, không phụ thuộc vector, nên thu bằng embed_fn giả là đủ.
            windows: list[str] = []

            def record(texts):
                windows.extend(texts)
                return [Embedder._fake(t) for t in texts]

            for text in docs.values():
                chunk(text, method, params, embed_fn=record)
            embedder(windows)
        t0 = time.perf_counter()
        chunks_by_doc = {d: chunk(text, method, params, embed_fn=embedder) for d, text in docs.items()}
        chunk_seconds = time.perf_counter() - t0
        all_chunks = [(d, c) for d, cs in chunks_by_doc.items() for c in cs]
        vecs = embedder([c.text for _, c in all_chunks])
        mat = np.vstack(vecs) if vecs else np.zeros((0, DIM), np.float32)
        mat = mat / np.linalg.norm(mat, axis=1, keepdims=True)
        rows_of = {}
        for i, (d, c) in enumerate(all_chunks):
            rows_of.setdefault(d, []).append(i)
        meta = [(d, c.start_char, c.end_char, len(c.text)) for d, c in all_chunks]
        metrics_list, latencies = [], []
        for q, qv in zip(questions, q_vecs):
            rows = [r for d in q["pool"] for r in rows_of.get(d, [])]
            qv = qv / np.linalg.norm(qv)
            t1 = time.perf_counter()
            scores = mat[rows] @ qv
            order = np.argsort(-scores, kind="stable")
            latencies.append((time.perf_counter() - t1) * 1000)
            ranked = [meta[rows[i]] for i in order]
            m = question_metrics(ranked, q)
            metrics_list.append(m)
            per_question.append({"dataset": name, "config": cname, "qid": q["qid"], **{k: round(v, 4) for k, v in m.items()}})
        lengths = np.array([len(c.text) for _, c in all_chunks])
        row = {"dataset": name, "config": cname, "group": group, "method": method, "params": json.dumps(params),
               "questions": len(questions),
               **{k: round(float(np.mean([m[k] for m in metrics_list])), 4) for k in metrics_list[0]},
               "latency_mean_ms": round(float(np.mean(latencies)), 3),
               "latency_p95_ms": round(float(np.percentile(latencies, 95)), 3),
               "chunks": len(all_chunks), "chunks_per_doc": round(len(all_chunks) / len(docs), 2),
               "chunk_len_mean": round(float(lengths.mean()), 1), "chunk_len_median": int(np.median(lengths)),
               "chunk_len_min": int(lengths.min()), "chunking_seconds": round(chunk_seconds, 2)}
        summary.append(row)
        scores_by_config[cname] = np.array([m["recall@5"] for m in metrics_list])
        print(f"  {cname:16} R@5={row['recall@5']:.3f} MRR={row['mrr@10']:.3f} nDCG={row['ndcg@10']:.3f} "
              f"R@5000c={row[f'recall@{BUDGET_CHARS}c']:.3f} len={row['chunk_len_mean']:.0f} n={row['chunks']}")
    return scores_by_config


def decide(scores: dict[str, np.ndarray]) -> dict:
    """Luật 1–2 (đăng ký): A = Recall@5 cao nhất; khoảng tin cậy bootstrap ghép cặp chứa 0 -> tương đương;
    trong nhóm tương đương chọn cách đơn giản nhất."""
    main = [c for c in SIMPLICITY if c in scores]
    best = max(main, key=lambda c: (scores[c].mean(), -SIMPLICITY.index(c)))
    comparisons, equivalent = {}, [best]
    for c in main:
        if c == best:
            continue
        lo, hi = paired_bootstrap(scores[best], scores[c])
        tie = lo <= 0 <= hi
        comparisons[c] = {"diff_mean": round(float((scores[best] - scores[c]).mean()), 4),
                          "ci95": [round(lo, 4), round(hi, 4)], "equivalent": tie}
        if tie:
            equivalent.append(c)
    winner = min(equivalent, key=SIMPLICITY.index)
    return {"best_recall@5": best, "equivalent_to_best": sorted(equivalent, key=SIMPLICITY.index),
            "winner": winner, "vs_best": comparisons}


def write_csv(path, rows):
    fields = []
    for r in rows:
        fields += [f for f in r if f not in fields]
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--embed", choices=["count", "fake", "real"], required=True)
    ap.add_argument("--datasets", default=",".join(DATASETS))
    ap.add_argument("--configs", default=",".join(CONFIGS))
    ap.add_argument("--cache", default=str(HERE / "cache" / "embeddings.sqlite"))
    ap.add_argument("--out", help="mặc định experiments/rag/results/chunking-<embed>-<thời gian>")
    args = ap.parse_args()

    datasets = [d for d in args.datasets.split(",") if (HERE / "data" / "prepared" / d / "docs.jsonl").exists()]
    skipped = sorted(set(args.datasets.split(",")) - set(datasets))
    if skipped:
        print(f"Chưa có dữ liệu đã chuẩn bị, bỏ qua: {skipped}")
    configs = args.configs.split(",")
    embedder = Embedder(args.embed, pathlib.Path(args.cache))

    per_question, summary, decisions = [], [], {}
    for name in datasets:
        scores = run_dataset(name, embedder, configs, per_question, summary)
        if args.embed != "count":
            decisions[name] = decide(scores)
            print(f"  -> {decisions[name]['winner']} (Recall@5 cao nhất: {decisions[name]['best_recall@5']}, "
                  f"tương đương: {decisions[name]['equivalent_to_best']})")

    if args.embed == "count":
        cost = embedder.needed_tokens / 1e6 * PRICE_PER_MTOK
        print(f"\nCẦN EMBEDDING (chưa có trong cache): {len(embedder.needed_texts):,} đoạn/câu, "
              f"{embedder.needed_tokens:,} token -> ~${cost:.3f}. Cửa sổ câu của semantic tính riêng ở trên; "
              f"đoạn semantic ước theo chế độ count (ranh giới thật phụ thuộc embedding thật).")
        return

    if args.embed == "real":
        cost = embedder.api_tokens / 1e6 * PRICE_PER_MTOK
        print(f"\nĐÃ GỌI API: {embedder.calls} request, {embedder.api_tokens:,} token, ~${cost:.4f}")
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = pathlib.Path(args.out or HERE / "results" / f"chunking-{args.embed}-{stamp}")
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "summary.csv", summary)
    write_csv(out / "per_question.csv", per_question)
    if decisions:
        wins = {}
        for d in decisions.values():
            wins[d["winner"]] = wins.get(d["winner"], 0) + 1
        top = max(wins.values())
        leaders = [c for c in SIMPLICITY if wins.get(c) == top]
        overall = leaders[0] if len(leaders) == 1 else "tie -> pooled rule (xem decision.json)"
        if len(leaders) > 1:
            pooled = {c: np.concatenate([np.array([r["recall@5"] for r in per_question
                                                   if r["config"] == c and r["dataset"] == ds])
                                         for ds in decisions]) for c in SIMPLICITY if c in configs}
            decisions["_pooled"] = decide(pooled)
            overall = decisions["_pooled"]["winner"]
        decisions["_default_for_conduit"] = {"wins_per_dataset": wins, "default": overall}
        (out / "decision.json").write_text(json.dumps(decisions, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"MẶC ĐỊNH CHO CONDUIT: {overall}  (số bộ thắng: {wins})")
    info = {"timestamp": stamp, "embed_mode": args.embed, "model": MODEL, "datasets": datasets,
            "configs": {c: CONFIGS[c] for c in configs}, "api_requests": embedder.calls,
            "api_tokens": embedder.api_tokens, "cost_usd": round(embedder.api_tokens / 1e6 * PRICE_PER_MTOK, 5),
            "note": "fake = vector giả, chỉ kiểm logic, KHÔNG phải kết quả" if args.embed == "fake" else ""}
    (out / "run_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"results -> {out}")


if __name__ == "__main__":
    main()
