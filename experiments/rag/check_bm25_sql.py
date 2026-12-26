"""K2a: đối chiếu BM25 tính trong PostgreSQL (V16 + KnowledgeBaseRepository.findBm25Chunks) với BM25 offline
(eval_retrieval_combo.bm25_scores) trên CÙNG đoạn và CÙNG câu hỏi. 0 USD: không embedding, không LLM.

Cách làm: cắt kho K1 (data/prepared-k1/<bộ>) bằng structure-500 như sản phẩm, nạp chunk_text vào một BẢNG TẠM trong
conduit-postgres (cột sinh bằng đúng hai hàm của V16, bảng mất khi phiên psql đóng, không đụng kb_chunks), chạy phần
BM25 của truy vấn sản phẩm cho từng câu dev, so với điểm Python. Báo: số câu có top-k trùng hoàn toàn, độ lệch điểm lớn
nhất, và các câu lệch kèm lý do (tách từ của PostgreSQL khác \\w+ ở dấu gạch dưới và ký tự số đặc biệt).

Cần: container conduit-postgres đang chạy và đã có V16 (backend đã khởi động một lần), hoặc --apply-v16 để tạo hai hàm
trong phiên tạm (không ghi lịch sử Flyway).

Chạy: experiments/rag/.venv/Scripts/python -I experiments/rag/check_bm25_sql.py --dataset mlqa --docs 40 --questions 30
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import pathlib
import random
import re
import subprocess
import sys
import unicodedata

sys.stdout.reconfigure(encoding="utf-8")
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "ai-service"))
import chunking  # noqa: E402

V16 = ROOT / "backend-gateway" / "src" / "main" / "resources" / "db" / "migration" / "V16__add_kb_chunks_bm25.sql"
K1, B, DEPTH = 1.2, 0.75, 50
_TOKEN = re.compile(r"\w+")


def tokens(text: str) -> list[str]:  # = eval_retrieval_combo.tokens
    return _TOKEN.findall(unicodedata.normalize("NFC", text).lower())


def bm25_python(terms: set[str], bags: list[collections.Counter], lengths: list[int]) -> list[float]:
    """= eval_retrieval_combo.bm25_scores, viết lại không cần numpy."""
    n, avg = len(bags), sum(lengths) / len(lengths)
    scores = [0.0] * n
    for term in terms:
        tf = [b[term] for b in bags]
        df = sum(1 for x in tf if x > 0)
        if df:
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            for i, x in enumerate(tf):
                if x:
                    scores[i] += idf * x * (K1 + 1) / (x + K1 * (1 - B + B * lengths[i] / avg))
    return scores


def dollar(s: str) -> str:
    tag = "t"
    while f"${tag}$" in s:
        tag += "x"
    return f"${tag}${s}${tag}$"


# Phần BM25 của KnowledgeBaseRepository.findBm25Chunks, đổi nguồn "docs" sang bảng tạm (không có agent/kb).
BM25_SQL = """
WITH q AS (SELECT array_agg(DISTINCT t) AS terms FROM unnest(tsvector_to_array(conduit_lexical_terms({question}))) t),
docs AS MATERIALIZED (SELECT id, lexical_tsv, lexical_len FROM bm25_check),
stats AS (SELECT CAST(count(*) AS double precision) AS n,
  CAST(NULLIF(avg(lexical_len), 0) AS double precision) AS avgdl FROM docs),
hits AS (SELECT d.id, d.lexical_len, u.lexeme, cardinality(u.positions) AS tf FROM docs d CROSS JOIN q
  CROSS JOIN LATERAL unnest(ts_filter(setweight(d.lexical_tsv, 'A', q.terms), CAST('{{a}}' AS "char"[]))) u
  WHERE q.terms IS NOT NULL),
df AS (SELECT lexeme, CAST(count(*) AS double precision) AS df FROM hits GROUP BY lexeme),
scored AS (SELECT h.id, sum(ln(1 + (s.n - f.df + 0.5) / (f.df + 0.5))
  * h.tf * 2.2 / (h.tf + 1.2 * (0.25 + 0.75 * h.lexical_len / s.avgdl))) AS score
  FROM hits h JOIN df f ON f.lexeme = h.lexeme CROSS JOIN stats s GROUP BY h.id)
SELECT {qno}, id, score FROM scored WHERE score > 0 ORDER BY score DESC, id LIMIT {depth};
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dataset", default="mlqa")
    ap.add_argument("--docs", type=int, default=40)
    ap.add_argument("--questions", type=int, default=30)
    ap.add_argument("--apply-v16", action="store_true", help="tạo hai hàm của V16 trong phiên tạm")
    args = ap.parse_args()

    base = HERE / "data" / "prepared-k1" / args.dataset / "dev"
    docs = {}
    for line in open(base / "docs.jsonl", encoding="utf-8"):
        d = json.loads(line)
        docs[d["doc_id"]] = d["text"]
    questions = [json.loads(line) for line in open(base / "questions.jsonl", encoding="utf-8")]
    rng = random.Random(42)
    qs = rng.sample([q for q in questions if q["doc_id"] in docs], args.questions)
    doc_ids = sorted({q["doc_id"] for q in qs})
    others = [d for d in sorted(docs) if d not in doc_ids]
    doc_ids += rng.sample(others, max(0, min(len(others), args.docs - len(doc_ids))))

    texts = [c.text for d in doc_ids for c in chunking.chunk(docs[d], "structure", {"size": 500})]
    bags = [collections.Counter(tokens(t)) for t in texts]
    lengths = [sum(b.values()) for b in bags]

    sql = ["\\set ON_ERROR_STOP on", "\\pset format unaligned", "\\pset tuples_only on", "BEGIN;"]
    if args.apply_v16:
        body = V16.read_text(encoding="utf-8")
        # Chỉ lấy hai lệnh CREATE FUNCTION (chú thích của V16 có dấu ";"). Cả phiên nằm trong BEGIN ... ROLLBACK nên
        # hai hàm biến mất khi xong, không ghi gì vào DB.
        sql += re.findall(r"CREATE FUNCTION .*?\$\$;", body, re.S)
    sql.append("CREATE TEMP TABLE bm25_check (id int PRIMARY KEY, chunk_text text NOT NULL,"
               " lexical_tsv tsvector GENERATED ALWAYS AS (conduit_lexical_terms(chunk_text)) STORED,"
               " lexical_len integer GENERATED ALWAYS AS (conduit_token_count(conduit_lexical_terms(chunk_text))) STORED);")
    for i, t in enumerate(texts):
        sql.append(f"INSERT INTO bm25_check (id, chunk_text) VALUES ({i}, {dollar(t)});")
    sql.append("SELECT -1, id, lexical_len FROM bm25_check ORDER BY id;")
    for qno, q in enumerate(qs):
        sql.append(BM25_SQL.format(question=dollar(q["question"]), qno=qno, depth=DEPTH))
    sql.append("ROLLBACK;")
    out = subprocess.run(["docker", "exec", "-i", "conduit-postgres", "psql", "-U", "conduit", "-d", "conduit", "-q"],
                         input="\n".join(sql), capture_output=True, text=True, encoding="utf-8")
    if out.returncode:
        sys.exit(out.stderr[-2000:])

    sql_rank: dict[int, list[tuple[int, float]]] = collections.defaultdict(list)
    sql_len = {}
    for line in out.stdout.splitlines():
        parts = line.split("|")
        if len(parts) != 3:
            continue
        a, b, c = int(parts[0]), int(parts[1]), float(parts[2])
        if a == -1:
            sql_len[b] = int(c)
        else:
            sql_rank[a].append((b, c))

    len_diff = sum(1 for i, n in enumerate(lengths) if sql_len.get(i) != n)
    exact, top10_same, max_dev, worst = 0, 0, 0.0, []
    for qno, q in enumerate(qs):
        scores = bm25_python(set(tokens(q["question"])), bags, lengths)
        py = sorted(((i, s) for i, s in enumerate(scores) if s > 0), key=lambda x: (-x[1], x[0]))[:DEPTH]
        got = sql_rank[qno]
        if [i for i, _ in py] == [i for i, _ in got]:
            exact += 1
        if [i for i, _ in py[:10]] == [i for i, _ in got[:10]]:
            top10_same += 1
        py_by = dict(py)
        dev = max((abs(py_by[i] - s) for i, s in got if i in py_by), default=0.0)
        max_dev = max(max_dev, dev)
        if [i for i, _ in py[:10]] != [i for i, _ in got[:10]]:
            diff_terms = set(tokens(q["question"])) ^ {t for t in re.sub(r"[^\w]+", " ", q["question"].lower()).split()}
            worst.append((q["qid"], q["question"][:80], sorted(diff_terms)[:5]))

    print(f"{args.dataset}: {len(texts)} đoạn từ {len(doc_ids)} tài liệu, {len(qs)} câu, độ sâu {DEPTH}")
    print(f"  độ dài đoạn (số từ) khác nhau giữa SQL và Python: {len_diff}/{len(texts)} đoạn")
    print(f"  top-{DEPTH} trùng hoàn toàn (thứ tự và tập): {exact}/{len(qs)} câu")
    print(f"  top-10 trùng hoàn toàn: {top10_same}/{len(qs)} câu")
    print(f"  lệch điểm lớn nhất trên đoạn chung: {max_dev:.2e}")
    for w in worst[:5]:
        print("  lệch top-10:", w)


if __name__ == "__main__":
    main()
