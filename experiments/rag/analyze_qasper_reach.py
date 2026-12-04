"""Hung (04/12): kiem gia thuyet "quy tac lien quan >=50% lam oan diem Qasper" (91/200 cau truot ca 4 cach).
Ket qua: gia thuyet bi bac bo (chi 1-1,5% cau khong the trung). Chay sau prepare_data.py qasper.

Kiem tra tinh 'co the trung' cua Qasper theo quy tac lien quan (>=50% ky tu bang chung nam trong MOT doan).
Khong embedding, khong goi API. Doc data/prepared/qasper (do prepare_data.py tao) va per_question.csv cua Khoa."""
import csv
import json
import os
import statistics
import sys
from collections import defaultdict

ROOT = str(__import__("pathlib").Path(__file__).resolve().parents[2])
sys.path.insert(0, os.path.join(ROOT, "ai-service"))
from chunking import chunk  # noqa: E402

base = os.path.join(ROOT, "experiments/rag/data/prepared/qasper")
docs = {}
for line in open(os.path.join(base, "docs.jsonl"), encoding="utf-8"):
    d = json.loads(line)
    docs[d["doc_id"]] = d["text"]
questions = [json.loads(l) for l in open(os.path.join(base, "questions.jsonl"), encoding="utf-8")]

CONFIGS = {
    "fixed": ("fixed", {"size": 1000, "overlap": 0}),
    "recursive": ("recursive", {"size": 1000, "overlap": 0}),
    "structure": ("structure", {"size": 1000, "overlap": 0, "min_size": 200}),
}
spans = {c: {} for c in CONFIGS}
for cname, (method, params) in CONFIGS.items():
    for doc_id, text in docs.items():
        spans[cname][doc_id] = [(ch.start_char, ch.end_char) for ch in chunk(text, method, params)]


def reachable(cname, q):
    """Bang chung nao co >=1 doan chua >=50% ky tu -> co the tinh la 'trung'."""
    out = []
    for ev in q["evidence"]:
        need = 0.5 * (ev["end"] - ev["start"])
        ok = any(max(0, min(e, ev["end"]) - max(s, ev["start"])) >= need for s, e in spans[cname][q["doc_id"]])
        out.append(ok)
    return out


recall5 = defaultdict(dict)
for r in csv.DictReader(open(os.path.join(ROOT, "experiments/rag/results/chunking-real-20261202-034033/per_question.csv"), encoding="utf-8")):
    if r["dataset"] == "qasper":
        recall5[r["qid"]][r["config"]] = float(r["recall@5"])

qid2q = {q["qid"]: q for q in questions}
print("cau hoi:", len(questions), "co diem Khoa:", len(recall5))
allmiss = [qid for qid, v in recall5.items() if all(v.get(c, 1) == 0 for c in ("fixed", "recursive", "structure", "semantic"))]
print("ca 4 cach deu truot:", len(allmiss))

lens = [e["end"] - e["start"] for q in questions for e in q["evidence"]]
print("tat ca bang chung (n=%d): trung vi %d, TB %.0f, max %d, >1000: %d (%.0f%%), >500: %d (%.0f%%)" % (
    len(lens), statistics.median(lens), statistics.mean(lens), max(lens),
    sum(1 for x in lens if x > 1000), 100 * sum(1 for x in lens if x > 1000) / len(lens),
    sum(1 for x in lens if x > 500), 100 * sum(1 for x in lens if x > 500) / len(lens)))

for cname in CONFIGS:
    # "khong the trung": khong bang chung nao cua cau hoi co doan dat nguong 50%
    unreachable_all = [qid for qid, q in qid2q.items() if not any(reachable(cname, q))]
    unreachable_in_miss = [qid for qid in allmiss if not any(reachable(cname, qid2q[qid]))]
    some_unreach = sum(1 for q in questions if not all(reachable(cname, q)))
    print(f"{cname:10} cau KHONG THE trung (moi bang chung deu khong co doan >=50%): {len(unreachable_all)}/200 ({len(unreachable_all)/2:.1f}%); "
          f"trong so cau truot ca 4 cach: {len(unreachable_in_miss)}/{len(allmiss)}; cau co it nhat 1 bang chung khong the trung: {some_unreach}")

# Bang chung cua cac cau truot: dai the nao, nam tron trong 1 doan khong
miss_lens = [e["end"] - e["start"] for qid in allmiss for e in qid2q[qid]["evidence"]]
hit_lens = [e["end"] - e["start"] for q in questions if q["qid"] not in set(allmiss) for e in q["evidence"]]
print("do dai bang chung - cau truot ca 4: trung vi %d, TB %.0f | cau con lai: trung vi %d, TB %.0f" % (
    statistics.median(miss_lens), statistics.mean(miss_lens), statistics.median(hit_lens), statistics.mean(hit_lens)))
print("so bang chung moi cau - truot: %.2f | con lai: %.2f" % (
    statistics.mean(len(qid2q[x]['evidence']) for x in allmiss),
    statistics.mean(len(q['evidence']) for q in questions if q['qid'] not in set(allmiss))))
# Qasper: nhieu bang chung moi cau; recall tinh theo ti le bang chung
more = sum(1 for q in questions if len(q["evidence"]) > 1)
print("cau co >1 bang chung:", more)
