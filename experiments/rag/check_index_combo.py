"""TASK-75 kiểm tổ hợp (bản đăng ký mục B, "theo Hùng"): cách chunking thắng (TASK-76: `fixed` 1000/0) + index
thắng (HNSW m=16, ef_construction=64, ef_search=40, iterative_scan=relaxed_order) trên Qasper. Báo chênh lệch
Recall@5 so với quét toàn bộ (chính xác). CHỈ BÁO CÁO, không chọn lại.

Mô phỏng đúng Conduit: mỗi câu hỏi là một agent giữ đoạn của 10 tài liệu trong `pool` của nó (như TASK-76), truy
vấn lọc `WHERE agent_id = ...`, sắp lại ở truy vấn ngoài (giống KnowledgeBaseRepository sau V5). Chấm bằng đúng hàm
của eval_chunking.py (đoạn liên quan = cùng tài liệu, chứa >= 50% bằng chứng).

Chỉ đọc embedding trong cache (TASK-76 đã gọi). Thiếu vector nào -> dừng, KHÔNG gọi API (không có key là dừng).

  experiments/rag/.venv/Scripts/python -I experiments/rag/check_index_combo.py
"""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import sys

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from eval_chunking import Embedder, chunk, load, question_metrics  # noqa: E402
from eval_index import ensure_database, vector_literal  # noqa: E402

DSN = "postgresql://conduit:conduit@localhost:5432/conduit_eval"
ADMIN_DSN = "postgresql://conduit:conduit@localhost:5432/conduit"
TABLE = "combo_chunks"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    os.environ.pop("LITELLM_MASTER_KEY", None)  # chắc chắn không gọi API: thiếu cache thì _request dừng
    docs, questions = load("qasper")
    emb = Embedder("real", HERE / "cache" / "embeddings.sqlite")
    q_vecs = [v / np.linalg.norm(v) for v in emb([q["question"] for q in questions])]
    chunks_by_doc = {d: chunk(t, "fixed", {"size": 1000, "overlap": 0}) for d, t in docs.items()}

    rows, meta = [], []  # rows: (id, agent_id, vector); meta[id] = (doc_id, start, end, length)
    agent_rows = []
    for a, q in enumerate(questions):
        ids = []
        for d in q["pool"]:
            for c in chunks_by_doc[d]:
                meta.append((d, c.start_char, c.end_char, len(c.text)))
                ids.append(len(meta) - 1)
        agent_rows.append(ids)
    texts = [None] * len(meta)
    for a, q in enumerate(questions):
        k = 0
        for d in q["pool"]:
            for c in chunks_by_doc[d]:
                texts[agent_rows[a][k]] = c.text
                k += 1
    vecs = emb(texts)
    mat = np.vstack([v / np.linalg.norm(v) for v in vecs]).astype(np.float32)
    print(f"Qasper: {len(questions)} câu hỏi = {len(questions)} agent; {len(meta):,} dòng (đoạn x agent)")

    exact, rows_out = [], []
    for a, (q, qv) in enumerate(zip(questions, q_vecs)):
        ids = agent_rows[a]
        order = np.argsort(-(mat[ids] @ qv), kind="stable")
        exact.append(question_metrics([meta[ids[i]] for i in order], q))

    ensure_database(ADMIN_DSN, DSN)
    conn = psycopg.connect(DSN, autocommit=True)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(conn)
    conn.execute(f"DROP TABLE IF EXISTS {TABLE}")
    conn.execute(f"CREATE TABLE {TABLE} (id integer PRIMARY KEY, agent_id integer NOT NULL, embedding vector(1536))")
    with conn.cursor().copy(f"COPY {TABLE} (id, agent_id, embedding) FROM STDIN WITH (FORMAT BINARY)") as copy:
        copy.set_types(["int4", "int4", "vector"])
        for a, ids in enumerate(agent_rows):
            for i in ids:
                copy.write_row((i, a, mat[i]))
    conn.execute(f"CREATE INDEX {TABLE}_agent_idx ON {TABLE} (agent_id)")
    conn.execute("SET maintenance_work_mem = '1GB'")
    conn.execute("SET max_parallel_maintenance_workers = 0")
    conn.execute(f"CREATE INDEX {TABLE}_hnsw ON {TABLE} USING hnsw (embedding vector_cosine_ops)"
                 f" WITH (m = 16, ef_construction = 64)")
    conn.execute(f"ANALYZE {TABLE}")
    conn.execute("SET hnsw.ef_search = 40")
    conn.execute("SET hnsw.iterative_scan = relaxed_order")

    k = 10  # lấy top-10 (đủ cho Recall@1..10, MRR@10, nDCG@10); Recall@5000c chỉ tính trên 10 đoạn này
    indexed, used_ann = [], 0
    for a, (q, qv) in enumerate(zip(questions, q_vecs)):
        lit = vector_literal(qv)
        sql = (f"WITH nearest AS MATERIALIZED (SELECT id, embedding <=> '{lit}'::vector AS distance FROM {TABLE}"
               f" WHERE agent_id = {a} ORDER BY distance LIMIT {k}) SELECT id FROM nearest ORDER BY distance + 0")
        ids = [r[0] for r in conn.execute(sql)]
        plan = conn.execute("EXPLAIN (FORMAT JSON) " + sql).fetchone()[0]
        used_ann += f"{TABLE}_hnsw" in json.dumps(plan)
        indexed.append(question_metrics([meta[i] for i in ids], q))
        rows_out.append({"qid": q["qid"], "recall@5_exact": exact[a]["recall@5"], "recall@5_hnsw": indexed[-1]["recall@5"]})
    conn.execute(f"DROP TABLE IF EXISTS {TABLE}")
    conn.close()

    r_exact = np.array([m["recall@5"] for m in exact])
    r_hnsw = np.array([m["recall@5"] for m in indexed])
    result = {
        "timestamp": dt.datetime.now().strftime("%Y%m%d-%H%M%S"),
        "dataset": "qasper", "questions": len(questions), "chunking": ["fixed", {"size": 1000, "overlap": 0}],
        "index": {"type": "hnsw", "m": 16, "ef_construction": 64, "ef_search": 40, "iterative_scan": "relaxed_order"},
        "rows": len(meta), "rows_per_agent_median": int(np.median([len(r) for r in agent_rows])),
        "planner_used_hnsw": f"{used_ann}/{len(questions)}",
        "recall@5_exact": round(float(r_exact.mean()), 4), "recall@5_hnsw": round(float(r_hnsw.mean()), 4),
        "recall@5_diff": round(float(r_hnsw.mean() - r_exact.mean()), 4),
        "questions_with_different_recall@5": int(np.sum(r_exact != r_hnsw)),
        "note": "Recall@5 exact khớp TASK-76 (fixed, Qasper) nếu cùng dữ liệu và cùng pool",
    }
    out = HERE / "results" / f"index-combo-qasper-{result['timestamp']}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "per_question.csv").open("w", encoding="utf-8") as fh:
        fh.write("qid,recall@5_exact,recall@5_hnsw\n")
        fh.writelines(f"{r['qid']},{r['recall@5_exact']},{r['recall@5_hnsw']}\n" for r in rows_out)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
