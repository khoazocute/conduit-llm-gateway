"""TASK-75 (phần B, index): cắt và embedding BEIR-FiQA cho eval_index.py, theo BẢN ĐĂNG KÝ (log-khoa.md mục B).

- Corpus 57.638 tài liệu -> `recursive` size 1000, overlap 0 (cố định trong bản đăng ký) -> đoạn.
- 648 câu hỏi tập test (`qrels/test.tsv`), dùng hết.
- Embedding `text-embedding-3-small` qua LiteLLM: DÙNG CHUNG cache sqlite và cách chia lô với eval_chunking.py
  (<= 2.048 đầu vào, <= 150.000 token tiktoken, <= 600.000 byte mỗi request; lỗi 4xx dừng ngay, giữ cache).

Chế độ (--embed):
  count  KHÔNG gọi API: đếm token chưa có trong cache (tiktoken cl100k_base) -> chi phí. Chạy trước để xin duyệt.
  fake   KHÔNG gọi API: vector giả theo nội dung, chỉ để kiểm eval_index.py. Số liệu vô nghĩa.
  real   Gọi API (có phí, cần duyệt D1).

Đầu ra (fake/real), mặc định experiments/rag/cache/fiqa-<embed>/ (lớn, không commit):
  chunks.npy (n x 1536, float32), chunks.jsonl (doc_id, index, start_char, end_char),
  queries.npy (648 x 1536), queries.jsonl (query_id, text), info.json.

Ví dụ:
  experiments/rag/.venv/Scripts/python -I experiments/rag/embed_fiqa.py --embed count
"""

from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from eval_chunking import DIM, MODEL, PRICE_PER_MTOK, Embedder, chunk  # noqa: E402

FIQA = HERE / "data" / "raw" / "fiqa" / "fiqa"
CHUNK_METHOD, CHUNK_PARAMS = "recursive", {"size": 1000, "overlap": 0}  # khóa trong bản đăng ký


def load_corpus() -> list[tuple[str, str]]:
    docs = []
    with (FIQA / "corpus.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            # FiQA không có tiêu đề (title rỗng); nếu có thì ghép như BEIR (tiêu đề + nội dung).
            text = f"{r['title']}\n\n{r['text']}" if r.get("title") else r["text"]
            docs.append((str(r["_id"]), text))
    return docs


def load_test_queries() -> list[tuple[str, str]]:
    with (FIQA / "qrels" / "test.tsv").open(encoding="utf-8") as fh:
        ids = list(dict.fromkeys(row["query-id"] for row in csv.DictReader(fh, delimiter="\t")))
    texts = {}
    with (FIQA / "queries.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            texts[str(r["_id"])] = r["text"]
    missing = [q for q in ids if q not in texts]
    if missing:
        sys.exit(f"{len(missing)} test query ids have no text, e.g. {missing[:3]}")
    return [(q, texts[q]) for q in ids]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--embed", choices=["count", "fake", "real"], required=True)
    ap.add_argument("--cache", default=str(HERE / "cache" / "embeddings.sqlite"))
    ap.add_argument("--out", help="mặc định experiments/rag/cache/fiqa-<embed>")
    ap.add_argument("--part", type=int, default=5000, help="số đoạn mỗi phần (giới hạn RAM)")
    args = ap.parse_args()

    docs = load_corpus()
    queries = load_test_queries()
    chunks_meta, chunk_texts, empty_docs = [], [], 0
    for doc_id, text in docs:
        parts = chunk(text, CHUNK_METHOD, CHUNK_PARAMS)
        if not parts:
            empty_docs += 1
        for c in parts:
            chunks_meta.append({"doc_id": doc_id, "index": c.index, "start_char": c.start_char,
                                "end_char": c.end_char})
            chunk_texts.append(c.text)
    multi = sum(1 for n in np.unique([m["doc_id"] for m in chunks_meta], return_counts=True)[1] if n > 1)
    print(f"FiQA: {len(docs):,} tài liệu -> {len(chunk_texts):,} đoạn ({CHUNK_METHOD} {CHUNK_PARAMS}); "
          f"{multi:,} tài liệu bị cắt thành > 1 đoạn; {empty_docs} tài liệu rỗng; {len(queries)} câu hỏi test")

    embedder = Embedder(args.embed, pathlib.Path(args.cache))
    out = pathlib.Path(args.out or HERE / "cache" / f"fiqa-{args.embed}")
    q_vecs = embedder([t for _, t in queries])
    # Theo từng phần, ghi thẳng ra file trên đĩa (memmap): không giữ cả ~77.000 vector (~470 MB) trong RAM.
    # 04/12 lần chạy đầu bị MemoryError khi máy còn ~1,5 GB RAM trống. Không đổi kết quả: mỗi đoạn vẫn một vector.
    c_mm = None
    if args.embed != "count":
        out.mkdir(parents=True, exist_ok=True)
        c_mm = np.lib.format.open_memmap(out / "chunks.npy", mode="w+", dtype=np.float32,
                                         shape=(len(chunk_texts), DIM))
    for start in range(0, len(chunk_texts), args.part):
        vecs = embedder(chunk_texts[start:start + args.part])
        if c_mm is not None:
            c_mm[start:start + len(vecs)] = np.stack(vecs)
        del vecs

    if args.embed == "count":
        cost = embedder.needed_tokens / 1e6 * PRICE_PER_MTOK
        print(f"CẦN EMBEDDING (chưa có trong cache): {len(embedder.needed_texts):,} đoạn/câu, "
              f"{embedder.needed_tokens:,} token -> ~${cost:.4f}")
        return

    c_mm.flush()
    del c_mm
    np.save(out / "queries.npy", np.stack(q_vecs).astype(np.float32))
    with (out / "chunks.jsonl").open("w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(m) + "\n" for m in chunks_meta)
    with (out / "queries.jsonl").open("w", encoding="utf-8") as fh:
        fh.writelines(json.dumps({"query_id": q, "text": t}, ensure_ascii=False) + "\n" for q, t in queries)
    info = {"embed_mode": args.embed, "model": MODEL, "dim": DIM, "chunking": [CHUNK_METHOD, CHUNK_PARAMS],
            "num_docs": len(docs), "num_chunks": len(chunk_texts), "docs_split": multi, "empty_docs": empty_docs,
            "num_queries": len(queries), "api_requests": embedder.calls, "api_tokens": embedder.api_tokens,
            "cost_usd": round(embedder.api_tokens / 1e6 * PRICE_PER_MTOK, 5),
            "note": "fake = vector giả, chỉ kiểm script" if args.embed == "fake" else ""}
    (out / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.embed == "real":
        print(f"ĐÃ GỌI API: {embedder.calls} request, {embedder.api_tokens:,} token, ~${info['cost_usd']:.4f}")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
