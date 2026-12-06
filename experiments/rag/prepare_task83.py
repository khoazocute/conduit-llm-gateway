"""TASK-83: chuẩn bị câu hỏi CHƯA DÙNG, có đáp án chuẩn, cho đánh giá đầu-cuối RAG (bản đăng ký ở docs/tasks/2026-11-16/log-hung.md).

Khác prepare_data.py: giữ ĐÁP ÁN CHUẨN (prepare_data.py chỉ giữ vị trí bằng chứng) và giữ cả câu KHÔNG TRẢ LỜI ĐƯỢC
của Qasper (cho Negative Rejection). Không đụng data/prepared/ (TASK-76) và data/prepared-76b/.

Quy tắc (đã đăng ký):
- Loại mọi qid đã dùng ở TASK-76/76b (cột qid của results/chunking-size-real-20261206-142239/per_question.csv).
- Mỗi bộ có đáp án: 200 câu bốc bằng Random(42) trên các câu hợp lệ còn lại (sắp theo qid trước khi bốc).
- Qasper-unanswerable: 100 câu mà MỌI người gán nhãn đều ghi unanswerable, bốc Random(42).
- Mỗi câu có pool 10 tài liệu = tài liệu của nó + 9 tài liệu khác lấy từ tài liệu của mẫu (cùng cách TASK-76).
- ConditionalQA không dùng: tập dev đã dùng hết ở TASK-76b, tập train chưa tải và đáp án có điều kiện nên F1 không rõ nghĩa.

Chạy: python prepare_task83.py  ->  data/prepared-83/{qasper,qasper_unanswerable,mlqa}/
"""
from __future__ import annotations

import csv
import json
import pathlib
import random
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prepare_data as pd  # noqa: E402

OUT = HERE / "data" / "prepared-83"
USED_CSV = HERE / "results" / "chunking-size-real-20261206-142239" / "per_question.csv"
N_ANSWERABLE = 200
N_UNANSWERABLE = 100
SEED = 42
POOL_DOCS = 10


def used_qids() -> set[str]:
    with USED_CSV.open(encoding="utf-8") as fh:
        return {row["qid"] for row in csv.DictReader(fh)}


def qasper_gold(raw: dict) -> tuple[dict[str, list[str]], set[str]]:
    """qid -> các đáp án chuẩn (mỗi người gán nhãn một đáp án), và tập qid mà MỌI người đều ghi unanswerable."""
    gold: dict[str, list[str]] = {}
    unanswerable: set[str] = set()
    for paper in raw.values():
        for qa in paper["qas"]:
            refs, all_unans = [], True
            for a in qa["answers"]:
                ans = a["answer"]
                if ans["unanswerable"]:
                    continue
                all_unans = False
                if ans.get("free_form_answer"):
                    refs.append(ans["free_form_answer"])
                elif ans.get("extractive_spans"):
                    refs.append(" ".join(ans["extractive_spans"]))
                elif ans.get("yes_no") is not None:
                    refs.append("yes" if ans["yes_no"] else "no")
            gold[qa["question_id"]] = refs
            if all_unans:
                unanswerable.add(qa["question_id"])
    return gold, unanswerable


def mlqa_gold() -> dict[str, list[str]]:
    path = pd.RAW / "mlqa" / "MLQA_V1" / "test" / "test-context-vi-question-vi.json"
    data = json.loads(path.read_text(encoding="utf-8"))["data"]
    return {qa["id"]: [a["text"] for a in qa["answers"]] for art in data for p in art["paragraphs"] for qa in p["qas"]}


def with_pool(picked: list[dict], rng: random.Random) -> list[dict]:
    sample_docs = sorted({q["doc_id"] for q in picked})
    for q in picked:
        others = [d for d in sample_docs if d != q["doc_id"]]
        q["pool"] = [q["doc_id"]] + rng.sample(others, min(POOL_DOCS - 1, len(others)))
    return picked


def write(name: str, docs: dict, questions: list[dict], info: dict) -> None:
    keep = {d for q in questions for d in q["pool"]}
    base = OUT / name
    base.mkdir(parents=True, exist_ok=True)
    with (base / "docs.jsonl").open("w", encoding="utf-8") as fh:
        for d in sorted(keep):
            fh.write(json.dumps({"doc_id": d, "text": docs[d]}, ensure_ascii=False) + "\n")
    with (base / "questions.jsonl").open("w", encoding="utf-8") as fh:
        for q in questions:
            fh.write(json.dumps(q, ensure_ascii=False) + "\n")
    (base / "report.json").write_text(json.dumps({**info, "questions": len(questions), "docs": len(keep)},
                                                 ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  {name}: {len(questions)} câu, {len(keep)} tài liệu -> {base}")


def main() -> None:
    used = used_qids()
    print(f"qid đã dùng ở TASK-76/76b: {len(used)}")

    # --- Qasper ---
    docs, questions, dropped, total, files = pd.load_qasper()
    raw = json.loads(files[0].read_text(encoding="utf-8"))
    gold, unanswerable = qasper_gold(raw)
    rest = sorted((q for q in questions if q["qid"] not in used and gold.get(q["qid"])), key=lambda q: q["qid"])
    print(f"qasper: {len(questions)} hợp lệ, {len(rest)} chưa dùng và có đáp án chuẩn")
    rng = random.Random(SEED)
    picked = with_pool(rng.sample(rest, min(N_ANSWERABLE, len(rest))), rng)
    for q in picked:
        q["answers"], q["answerable"] = gold[q["qid"]], True
    write("qasper", docs, picked, {"source_sha256": pd.sha256(files[0]), "seed": SEED, "excluded_used": len(used)})

    # Qasper không trả lời được: dùng lại docs, không có bằng chứng.
    qtext = {qa["question_id"]: (pid, qa["question"]) for pid, p in raw.items() for qa in p["qas"]}
    cand = sorted(q for q in unanswerable if q in qtext and qtext[q][0] in docs and q not in used)
    rng2 = random.Random(SEED)
    chosen = rng2.sample(cand, min(N_UNANSWERABLE, len(cand)))
    unq = [{"qid": q, "doc_id": qtext[q][0], "question": qtext[q][1], "evidence": [], "answers": [],
            "answerable": False} for q in chosen]
    with_pool(unq, rng2)
    write("qasper_unanswerable", docs, unq,
          {"source_sha256": pd.sha256(files[0]), "seed": SEED, "candidates": len(cand)})

    # --- MLQA tiếng Việt ---
    docs, questions, dropped, total, files = pd.load_mlqa()
    mgold = mlqa_gold()
    rest = sorted((q for q in questions if q["qid"] not in used and mgold.get(q["qid"])), key=lambda q: q["qid"])
    print(f"mlqa: {len(questions)} hợp lệ, {len(rest)} chưa dùng")
    rng = random.Random(SEED)
    picked = with_pool(rng.sample(rest, min(N_ANSWERABLE, len(rest))), rng)
    for q in picked:
        q["answers"], q["answerable"] = mgold[q["qid"]], True
    write("mlqa", docs, picked, {"source_sha256": pd.sha256(files[0]), "seed": SEED, "excluded_used": len(used)})


if __name__ == "__main__":
    main()
