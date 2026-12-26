"""H2 (21/12): chẩn đoán lỗi của nhánh structure-500 trong TASK-83. Chỉ đọc cache và log cũ, không gọi API.

Dựng lại ngữ cảnh từ cache embedding, rồi xác nhận từng ngữ cảnh đúng là bản đã gửi bằng cách so khóa băm yêu cầu
với raw_calls.jsonl.gz. Cần rescore_task83.py chạy trước (đọc Answer Recall, Gold-in-answer).

Xuất: cases.jsonl (51 câu có đủ bằng chứng mà bị từ chối, kèm đoạn), all_questions.csv (mọi câu, phân loại),
topk_budget.csv (giữ bằng chứng theo top k và ngân sách), report.md.
"""
from __future__ import annotations

import collections
import csv
import gzip
import json
import statistics
from contextlib import closing

import numpy as np

import eval_rag_e2e as e
from eval_chunking_size import budget_recall
from probe_context_offline import cached, read_cache

CONFIG = "structure-500"
RESCORE = e.HERE / "results" / "rag-e2e-task83-rescore-20261224"
OUT = e.HERE / "results" / "rag-e2e-task83-h2-offline-20261224"
TOPK, BUDGETS = [1, 3, 5, 10], [1000, 2000, 3000, 5000]


def span_of(item: dict) -> tuple:
    return item["doc"], item["start"], item["end"], item["len"]


def covers_evidence(item: dict, q: dict) -> bool:
    return e.overlap_with_evidence(item, q) > 0


def classify(row: dict, right_doc: bool) -> str:
    """Nhãn tự động, chỉ dùng thứ kiểm được bằng dữ liệu. Nhãn *_candidate cần người xác nhận."""
    if not row["answerable"]:
        return "negative_rejected" if row["refused"] else "answered_unanswerable"
    cr, refused = row["ctx_recall"], row["refused"]
    if cr == 0:
        kind = "missing_evidence" if right_doc else "wrong_document_retrieval"
    elif cr < 1:
        kind = "partial_evidence"
    else:
        kind = "full_evidence"
    if refused:
        return ("false_refusal_" + kind) if kind == "full_evidence" else (kind + "_refused")
    if (row["gold_in_answer"] or row["answer_recall"] == 1) and row["f1"] < 0.3:
        return "metric_mismatch_candidate"
    if row["answer_recall"] == 0:
        return "incorrect_generation_candidate" if kind == "full_evidence" else kind + "_answered_no_overlap"
    return "undetermined"


def load_rows() -> dict[tuple[str, str, str], dict]:
    rows = {}
    with (e.HERE / "results/rag-e2e-real-task83-20261212-230651/per_question.csv").open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            r["answerable"], r["refused"] = r["answerable"] == "True", r["refused"] == "True"
            r["f1"] = float(r["f1"]) if r["f1"] else None
            r["ctx_recall"] = float(r["ctx_recall"]) if r["ctx_recall"] else None
            r["ctx_precision"] = float(r["ctx_precision"]) if r["ctx_precision"] else None
            rows[r["dataset"], r["config"], r["qid"]] = r
    with (RESCORE / "per_question.csv").open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["answer_recall"]:
                rows[r["dataset"], r["config"], r["qid"]].update(
                    answer_recall=float(r["answer_recall"]), gold_in_answer=int(r["gold_in_answer"]))
    return rows


def sent_requests() -> dict[str, str]:
    """khóa băm yêu cầu trả lời -> nội dung model trả về, từ log của lần chạy thật."""
    path = e.HERE / "results/rag-e2e-real-task83-20261212-230651/raw_calls.jsonl.gz"
    out = {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r.get("kind") == "answer":
                response = r.get("response") or {}
                out[r["key"]] = response.get("content") if isinstance(response, dict) else None
    return out


def rank_pools(db):
    """Trả về (dataset, câu hỏi, danh sách đoạn đã xếp hạng kèm khoảng cách) đúng cách làm của TASK-83."""
    for name in e.DATASETS + [e.UNANSWERABLE]:
        docs, questions = e.load(name)
        items = [(d, c) for d, text in docs.items() for c in e.chunk(text, *e.CONFIGS[CONFIG])]
        mat = cached(db, [c.text for _, c in items])
        by_doc = collections.defaultdict(list)
        for i, (d, _) in enumerate(items):
            by_doc[d].append(i)
        for q, v in zip(questions, cached(db, [q["question"] for q in questions])):
            ids = [i for d in q["pool"] for i in by_doc[d]]
            sims = mat[ids] @ v
            ranked = []
            for j in np.argsort(-sims, kind="stable"):
                d, c = items[ids[j]]
                ranked.append({"doc": d, "start": c.start_char, "end": c.end_char, "len": len(c.text),
                               "text": c.text, "index": c.index, "distance": float(1 - sims[j])})
            yield name, q, ranked, docs


def topk_row(name: str, label: str, picked: list[dict], q: dict) -> dict:
    chars = sum(it["len"] for it in picked)
    recall = budget_recall([span_of(it) for it in picked], q, 10 ** 9)
    useful = sum(e.overlap_with_evidence(it, q) for it in picked)
    return {"dataset": name, "cut": label, "recall": recall, "full": recall == 1, "chars": chars,
            "useful_ratio": min(1.0, useful / max(1, chars)),
            "gold_literal": any(g and g in it["text"] for g in q["answers"] for it in picked)}


def main() -> None:
    rows, sent = load_rows(), sent_requests()
    cases, table, cuts = [], [], []
    verified = 0
    with closing(read_cache()) as db:
        for name, q, ranked, docs in rank_pools(db):
            r = rows[name, CONFIG, q["qid"]]
            picked = e.select(ranked, e.BUDGET)
            ctx = e.reference_context([(it["doc"], it["index"], it["text"]) for it in picked])
            key, _ = e.LLM.request(e.build_messages(q["question"], ctx), e.ANSWER_MAX_TOKENS)
            if key not in sent or len(picked) != int(r["n_chunks"]):
                raise SystemExit(f"Ngữ cảnh dựng lại khác bản đã gửi: {name} {q['qid']}")
            verified += 1
            right_doc = r["answerable"] and any(it["doc"] == q["doc_id"] for it in picked)
            label = classify(r, right_doc)
            evidence_ranks = [i for i, it in enumerate(picked, 1) if r["answerable"] and covers_evidence(it, q)]
            wrong = sum(it["doc"] != q["doc_id"] for it in picked) / len(picked) if r["answerable"] else None
            others = {c: rows[name, c, q["qid"]] for c in e.CONFIGS if c != CONFIG}
            table.append({"dataset": name, "qid": q["qid"], "answerable": r["answerable"], "label": label,
                          "status": r["status"], "refused": r["refused"], "f1": r["f1"],
                          "answer_recall": r.get("answer_recall"), "gold_in_answer": r.get("gold_in_answer"),
                          "ctx_recall": r["ctx_recall"], "ctx_precision": r["ctx_precision"],
                          "context_chars": sum(it["len"] for it in picked), "n_chunks": len(picked),
                          "first_evidence_rank": evidence_ranks[0] if evidence_ranks else None,
                          "first_evidence_distance": round(picked[evidence_ranks[0] - 1]["distance"], 4)
                          if evidence_ranks else None,
                          "top1_distance": round(picked[0]["distance"], 4),
                          "wrong_doc_share": None if wrong is None else round(wrong, 4),
                          "answered_in_other_chunkings": sum(not o["refused"] for o in others.values()),
                          "correct_in_other_chunkings": sum(
                              not o["refused"] and bool(o.get("gold_in_answer")) for o in others.values())})
            if r["answerable"]:
                for k in TOPK:
                    cuts.append(topk_row(name, f"top{k}", ranked[:k], q) | {"label": label})
                for budget in BUDGETS:
                    cuts.append(topk_row(name, f"{budget}c", e.select(ranked, budget), q) | {"label": label})
            if label == "false_refusal_full_evidence":
                cases.append(table[-1] | {
                    "question": q["question"], "gold_answers": q["answers"],
                    "evidence": [docs[q["doc_id"]][ev["start"]:ev["end"]] for ev in q["evidence"]],
                    "answer": r["answer"],
                    "gold_literal_in_context": any(g and g in it["text"] for g in q["answers"] for it in picked),
                    "other_chunkings": {c: {"refused": o["refused"], "answer": o["answer"]} for c, o in others.items()},
                    "chunks": [{"rank": i, "doc": it["doc"], "index": it["index"], "chars": it["len"],
                                "distance": round(it["distance"], 4), "has_evidence": covers_evidence(it, q),
                                "has_gold_literal": any(g and g in it["text"] for g in q["answers"]),
                                "text": it["text"]} for i, it in enumerate(picked, 1)]})

    OUT.mkdir(parents=True, exist_ok=True)
    e.write_csv(OUT / "all_questions.csv", table)
    with (OUT / "cases.jsonl").open("w", encoding="utf-8") as fh:
        for c in cases:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    summary = []
    for name in e.DATASETS:
        refused39 = {(c["qid"]) for c in cases if c["dataset"] == name}
        for cut in [f"top{k}" for k in TOPK] + [f"{b}c" for b in BUDGETS]:
            sel = [c for c in cuts if c["dataset"] == name and c["cut"] == cut]
            bad = [c for c in sel if c["label"] == "false_refusal_full_evidence"]
            mean = lambda k, s=sel: round(statistics.mean(float(c[k]) for c in s), 4)  # noqa: E731
            summary.append({"dataset": name, "cut": cut, "n": len(sel), "context_recall": mean("recall"),
                            "full_evidence_share": mean("full"), "context_chars": mean("chars"),
                            "useful_char_ratio": mean("useful_ratio"), "gold_literal_share": mean("gold_literal"),
                            "refused_cases_n": len(refused39),
                            "refused_cases_keeping_full_evidence": sum(c["full"] for c in bad)})
    e.write_csv(OUT / "topk_budget.csv", summary)
    (OUT / "report.md").write_text(report(table, summary, verified, rows), encoding="utf-8")
    print(f"xác nhận {verified} ngữ cảnh khớp raw_calls; {len(cases)} ca từ chối đủ bằng chứng -> {OUT}")


def report(table: list[dict], summary: list[dict], verified: int, rows: dict) -> str:
    lines = ["# H2 offline - chẩn đoán nhánh structure-500 của TASK-83 (DEV)", "",
             f"- Sinh bởi `h2_diagnose.py`, 0 USD. {verified} ngữ cảnh dựng lại trùng khóa băm với yêu cầu đã gửi.",
             "- Nhãn `*_candidate` và `undetermined` cần người đọc mới kết luận được.", "",
             "## Phân loại tự động", "", "| Nhãn | Qasper | MLQA | Qasper không đáp án |", "|---|---:|---:|---:|"]
    sets = e.DATASETS + [e.UNANSWERABLE]
    for label in sorted({t["label"] for t in table}):
        lines.append(f"| {label} | " + " | ".join(
            str(sum(t["label"] == label and t["dataset"] == s for t in table)) for s in sets) + " |")
    lines += ["", "## Đối chứng: câu đủ bằng chứng, bị từ chối so với được trả lời", "",
              "| Bộ | Nhóm | n | Đoạn bằng chứng đầu ở top 3 | Hạng trung vị | Cosine distance đoạn bằng chứng "
              "(trung vị) | Cosine distance top 1 (trung vị) | Tỷ lệ đoạn sai tài liệu | Số đoạn |",
              "|" + "---|" * 9]
    for name in e.DATASETS:
        for label, refused in (("bị từ chối", True), ("được trả lời", False)):
            sel = [t for t in table if t["dataset"] == name and t["ctx_recall"] == 1 and t["refused"] == refused]
            med = lambda k: statistics.median(t[k] for t in sel if t[k] is not None)  # noqa: E731
            top3 = sum(t["first_evidence_rank"] <= 3 for t in sel)
            lines.append(f"| {name} | {label} | {len(sel)} | {top3}/{len(sel)} | {med('first_evidence_rank'):g} | "
                         f"{med('first_evidence_distance'):.3f} | {med('top1_distance'):.3f} | "
                         f"{statistics.mean(t['wrong_doc_share'] for t in sel):.3f} | {med('n_chunks'):g} |")
    lines += ["", "## Cùng câu, cùng prompt, khác cách cắt (đầu ra đã lưu)", "",
              "| Bộ | Ca từ chối đủ bằng chứng | Trả lời được ở ít nhất 1 cách cắt khác | Có Gold-in-answer ở ít nhất "
              "1 cách cắt khác | Từ chối ở cả 4 cách cắt |", "|---|---:|---:|---:|---:|"]
    for name in e.DATASETS:
        sel = [t for t in table if t["dataset"] == name and t["label"] == "false_refusal_full_evidence"]
        lines.append(f"| {name} | {len(sel)} | {sum(t['answered_in_other_chunkings'] > 0 for t in sel)} | "
                     f"{sum(t['correct_in_other_chunkings'] > 0 for t in sel)} | "
                     f"{sum(t['answered_in_other_chunkings'] == 0 for t in sel)} |")
    filtered = []
    for name in e.DATASETS:
        for arm in e.FILTER_ARMS:
            lost = sum(1 for (d, c, qid), r in rows.items() if d == name and c == arm and r["answerable"]
                       and r["ctx_recall"] < rows[d, e.BASELINE, qid]["ctx_recall"])
            filtered.append(f"- {name}, {arm}: {lost} câu mất một phần hoặc toàn bộ bằng chứng so với fixed-1000.")
    lines += ["", "## Bằng chứng bị bộ lọc bỏ (nhánh lọc, fixed-1000)", ""] + filtered
    lines += ["", "## Giữ bằng chứng theo top k và ngân sách (chỉ truy hồi, không suy ra chất lượng sinh)", "",
              "| Bộ | Cắt | Context Recall | Tỷ lệ câu đủ bằng chứng | Ký tự ngữ cảnh | Tỷ lệ ký tự hữu ích | "
              "Có đáp án nguyên văn | Ca từ chối còn đủ bằng chứng |", "|" + "---|" * 8]
    for s in summary:
        lines.append(f"| {s['dataset']} | {s['cut']} | {s['context_recall']:.1%} | {s['full_evidence_share']:.1%} | "
                     f"{s['context_chars']:.0f} | {s['useful_char_ratio']:.1%} | {s['gold_literal_share']:.1%} | "
                     f"{s['refused_cases_keeping_full_evidence']}/{s['refused_cases_n']} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
