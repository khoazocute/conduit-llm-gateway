"""Tập TEST CUỐI của phase RAG evolve (RAG_evolve.md mục 7). Chỉ chạy đánh giá trên tập này MỘT LẦN, ở cuối.

Chép logic của prepare_task83.py (đáp án chuẩn, pool 10 tài liệu, Random(42) trên danh sách sắp theo qid), khác ở:
- Loại MỌI câu đã xuất hiện trong kết quả đã commit, không chỉ TASK-76/76b:
  cột `qid` của mọi results/*/*.csv (TASK-76, 76b, 81, 82, 83, cổng liên quan, truy hồi lai...),
  data/task81_qasper.jsonl, và câu hỏi (so theo chữ) của results/probe-answer-contract-*/answers.jsonl.
  Chỉ dựa vào file đã commit nên máy nào chạy cũng ra cùng mẫu. Nếu máy có data/prepared*, kiểm thêm rằng mọi
  qid trong đó đã nằm trong tập loại (không thì dừng).
- Qasper KHÔNG có đáp án: tập test v0.3 chỉ có 79 câu mà mọi người gán nhãn đều ghi unanswerable, TASK-83 đã dùng
  hết. Lấy từ gói train-dev v0.3 cùng nguồn chính thức (data/raw/qasper-dev/), theo thứ tự chất lượng nhãn:
  toàn bộ 60 câu của dev (26 câu 2 người cùng ghi unanswerable, 34 câu 1 người), rồi bốc thêm từ train bằng
  Random(42) cho đủ N_UNANSWERABLE. Mỗi câu ghi `split` và `n_annotators` để báo riêng nhóm nhãn chắc (>= 2 người).
  Không huấn luyện gì nên dùng câu của tập train để đánh giá vẫn hợp lệ.

Không gọi API, không tốn phí. Đầu ra (gitignore, sinh lại được): data/prepared-final/{qasper,qasper_unanswerable,mlqa}/
report.json có SHA-256 của questions.jsonl và docs.jsonl: chép vào log-khoa.md để chứng minh tập test không đổi.

Chạy (cờ -I: không nạp module từ thư mục hiện tại khi đọc dữ liệu tải về):
  experiments/rag/.venv/Scripts/python -I experiments/rag/prepare_final.py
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
from prepare_task83 import mlqa_gold, qasper_gold  # noqa: E402

OUT = HERE / "data" / "prepared-final"
QASPER_EXTRA = pd.RAW / "qasper-dev"
QASPER_DEV = QASPER_EXTRA / "qasper-dev-v0.3.json"
QASPER_TRAIN = QASPER_EXTRA / "qasper-train-v0.3.json"
N_ANSWERABLE = 200
N_UNANSWERABLE = 100
SEED = 42
POOL_DOCS = 10


def used_questions() -> tuple[set[str], set[str], list[str]]:
    """(qid đã dùng, câu hỏi đã dùng theo chữ, nguồn) - chỉ từ file đã commit."""
    qids, texts, sources = set(), set(), []
    for f in sorted((HERE / "results").glob("*/*.csv")):
        with f.open(encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            if "qid" not in (reader.fieldnames or []):
                continue
            before = len(qids)
            qids |= {row["qid"] for row in reader if row["qid"]}
            sources.append(f"{f.parent.name}/{f.name}: +{len(qids) - before}")
    task81 = HERE / "data" / "task81_qasper.jsonl"
    with task81.open(encoding="utf-8") as fh:
        qids |= {json.loads(line)["qid"] for line in fh}
    for f in sorted((HERE / "results").glob("probe-answer-contract-*/answers.jsonl")):
        with f.open(encoding="utf-8") as fh:
            texts |= {json.loads(line)["question"].strip() for line in fh if line.strip()}
    return qids, texts, sources


def check_local_prepared(used: set[str]) -> None:
    """Mọi mẫu cũ có trên máy phải nằm trọn trong tập loại; nếu không, tập loại thiếu nguồn -> dừng."""
    for f in sorted((HERE / "data").glob("prepared*/*/questions.jsonl")):
        if f.parent.parent == OUT:
            continue
        with f.open(encoding="utf-8") as fh:
            missing = {json.loads(line)["qid"] for line in fh} - used
        if missing:
            sys.exit(f"{f}: {len(missing)} qid đã dùng nhưng không có trong kết quả đã commit, dừng.")
        print(f"  kiểm {f.parent.parent.name}/{f.parent.name}: nằm trọn trong tập loại")


def unused(questions: list[dict], used: set[str], used_text: set[str]) -> list[dict]:
    return sorted((q for q in questions if q["qid"] not in used and q["question"].strip() not in used_text),
                  key=lambda q: q["qid"])


def with_pool(picked: list[dict], rng: random.Random) -> list[dict]:
    sample_docs = sorted({q["doc_id"] for q in picked})
    for q in picked:
        others = [d for d in sample_docs if d != q["doc_id"]]
        q["pool"] = [q["doc_id"]] + rng.sample(others, min(POOL_DOCS - 1, len(others)))
    return picked


def write(name: str, docs: dict, questions: list[dict], info: dict) -> None:
    keep = sorted({d for q in questions for d in q["pool"]})
    base = OUT / name
    base.mkdir(parents=True, exist_ok=True)
    docs_path, q_path = base / "docs.jsonl", base / "questions.jsonl"
    with docs_path.open("w", encoding="utf-8", newline="\n") as fh:
        for d in keep:
            fh.write(json.dumps({"doc_id": d, "text": docs[d]}, ensure_ascii=False) + "\n")
    with q_path.open("w", encoding="utf-8", newline="\n") as fh:
        for q in questions:
            fh.write(json.dumps(q, ensure_ascii=False) + "\n")
    report = {**info, "questions": len(questions), "docs": len(keep),
              "questions_sha256": pd.sha256(q_path), "docs_sha256": pd.sha256(docs_path)}
    (base / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  {name}: {len(questions)} câu, {len(keep)} tài liệu, questions sha256 {report['questions_sha256'][:12]}…")


def answerable(name: str, loader, gold_of, used: set[str], used_text: set[str]) -> None:
    docs, questions, dropped, total, files = loader()
    gold = gold_of(files[0])
    rest = [q for q in unused(questions, used, used_text) if gold.get(q["qid"])]
    print(f"{name}: {total} câu gốc, {len(questions)} hợp lệ, {len(rest)} chưa dùng và có đáp án chuẩn")
    if len(rest) < N_ANSWERABLE:
        sys.exit(f"{name}: chỉ còn {len(rest)} câu, cần {N_ANSWERABLE}; dừng.")
    rng = random.Random(SEED)
    picked = with_pool(rng.sample(rest, N_ANSWERABLE), rng)
    for q in picked:
        q["answers"], q["answerable"] = gold[q["qid"]], True
    write(name, docs, picked, {"source_sha256": pd.sha256(files[0]), "seed": SEED, "candidates": len(rest),
                               "dropped": dropped, "excluded_used": len(used)})


def unanswerable(used: set[str], used_text: set[str]) -> None:
    """Câu mà MỌI người gán nhãn đều ghi unanswerable: hết dev trước, rồi train (Random(42)) cho đủ."""
    docs, chosen, sources = {}, [], {}
    for split, path in (("dev", QASPER_DEV), ("train", QASPER_TRAIN)):
        split_docs, *_ = pd.load_qasper(path)
        raw = json.loads(path.read_text(encoding="utf-8"))
        _, unans = qasper_gold(raw)
        cand = [{"qid": qa["question_id"], "doc_id": pid, "question": qa["question"], "evidence": [],
                 "answers": [], "answerable": False, "split": split, "n_annotators": len(qa["answers"])}
                for pid, p in raw.items() for qa in p["qas"] if qa["question_id"] in unans and pid in split_docs]
        cand = unused(cand, used, used_text)
        need = N_UNANSWERABLE - len(chosen)
        take = cand if len(cand) <= need else random.Random(SEED).sample(cand, need)
        chosen += take
        docs.update(split_docs)
        sources[split] = {"file": path.name, "sha256": pd.sha256(path), "candidates": len(cand), "taken": len(take)}
        print(f"qasper_unanswerable/{split}: {len(cand)} câu ứng viên, lấy {len(take)}")
        if len(chosen) >= N_UNANSWERABLE:
            break
    strong = sum(q["n_annotators"] >= 2 for q in chosen)
    with_pool(chosen, random.Random(SEED))
    write("qasper_unanswerable", docs, chosen,
          {"sources": sources, "seed": SEED, "n_annotators_ge2": strong, "excluded_used": len(used)})


def main() -> None:
    if not (QASPER_DEV.exists() and QASPER_TRAIN.exists()):
        sys.exit("Thiếu data/raw/qasper-dev/qasper-{dev,train}-v0.3.json: xem data/README.md.")
    used, used_text, sources = used_questions()
    print(f"Câu đã dùng (từ file đã commit): {len(used)} qid, {len(used_text)} câu theo chữ")
    for s in sources:
        print("  " + s)
    check_local_prepared(used)

    def qasper_gold_of(path: pathlib.Path) -> dict[str, list[str]]:
        return qasper_gold(json.loads(path.read_text(encoding="utf-8")))[0]

    answerable("qasper", pd.load_qasper, qasper_gold_of, used, used_text)
    unanswerable(used, used_text)
    answerable("mlqa", pd.load_mlqa, lambda _path: mlqa_gold(), used, used_text)


if __name__ == "__main__":
    main()
