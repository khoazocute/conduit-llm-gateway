"""TASK-76: đưa các bộ benchmark về khuôn chung theo BẢN ĐĂNG KÝ TRƯỚC (log-khoa.md, commit f870a43).

Đầu ra mỗi bộ, thư mục `experiments/rag/data/prepared/<bộ>/`:
  docs.jsonl       {"doc_id", "text"}                      text ĐÃ qua chunking.normalize()
  questions.jsonl  {"qid", "doc_id", "question", "evidence": [{"start", "end"}], "pool": [doc_id x 10]}
  report.json      số câu gốc, số câu bị loại theo lý do, số câu lấy mẫu, mã băm file gốc

Vị trí bằng chứng tính trên văn bản đã normalize, nên khớp trực tiếp với start_char/end_char của chunker.
Chỉ đọc dữ liệu trong data/raw/ (tải từ nguồn chính thức, xem data/README.md). Không gọi API, không tốn phí.

Chạy (cờ -I: không nạp module từ thư mục hiện tại khi đọc dữ liệu tải về):
  experiments/rag/.venv/Scripts/python -I experiments/rag/prepare_data.py qasper conditionalqa nq
  experiments/rag/.venv/Scripts/python -I experiments/rag/prepare_data.py --task76b      # TASK-76b, mẫu mở rộng
"""

from __future__ import annotations

import hashlib
import html
import json
import pathlib
import random
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "ai-service"))
from chunking import normalize  # noqa: E402

RAW = HERE / "data" / "raw"
OUT = HERE / "data" / "prepared"
SEED = 42
SAMPLE_SIZE = 200
POOL_DOCS = 10
# TASK-76b (dang-ky-76b.md + 4 điểm Hùng chốt 05/12, log-khoa.md): tổng số câu mỗi bộ; ghi ra thư mục RIÊNG.
OUT_76B = HERE / "data" / "prepared-76b"
TASK76B_TOTAL = {"qasper": 400, "conditionalqa": 271, "mlqa": 400}


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def locate(doc: str, evidence: str, hint: int | None = None) -> tuple[int, int] | None:
    """Vị trí bằng chứng (đã normalize) trong tài liệu đã normalize. Nhiều chỗ -> gần `hint` nhất (hoặc chỗ đầu)."""
    needle = normalize(evidence)
    if not needle:
        return None
    hits, pos = [], doc.find(needle)
    while pos != -1:
        hits.append(pos)
        pos = doc.find(needle, pos + 1)
    if not hits:
        return None
    best = min(hits, key=lambda p: abs(p - hint)) if hint is not None else hits[0]
    return best, best + len(needle)


# ---------------------------------------------------------------------------------------------
# Từng bộ: trả (docs: {doc_id: text đã normalize}, questions: [dict], loại: {lý do: số}, tổng câu gốc, file gốc)
# ---------------------------------------------------------------------------------------------


def load_qasper(path: pathlib.Path | None = None):
    """Mặc định tập test v0.3. `path` khác (dev/train v0.3) chỉ dùng cho tập test cuối (prepare_final.py)."""
    path = path or RAW / "qasper" / "qasper-test-v0.3.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    docs, questions, dropped, total = {}, [], {}, 0

    def drop(reason):
        dropped[reason] = dropped.get(reason, 0) + 1

    for pid, paper in data.items():
        parts = [f"# {paper['title']}", "## Abstract", paper["abstract"]]
        for sec in paper["full_text"]:
            name = sec.get("section_name")
            if name:
                # "Method ::: Data" = mục con -> thêm một cấp tiêu đề cho mỗi ":::".
                level = 2 + name.count(":::")
                parts.append("#" * level + " " + name.split(":::")[-1].strip())
            parts += [p for p in sec["paragraphs"] if p and p.strip()]
        text = normalize("\n\n".join(parts))
        docs[pid] = text
        for qa in paper["qas"]:
            total += 1
            # Người gán nhãn ĐẦU TIÊN có bằng chứng và trả lời được.
            ann = next((a["answer"] for a in qa["answers"]
                        if not a["answer"]["unanswerable"] and a["answer"]["evidence"]), None)
            if ann is None:
                drop("unanswerable_or_no_evidence")
                continue
            if any(e.startswith("FLOAT SELECTED") for e in ann["evidence"]):
                drop("table_or_figure_evidence")
                continue
            spans = [locate(text, e) for e in ann["evidence"]]
            if any(s is None for s in spans):
                drop("evidence_not_found")
                continue
            questions.append({"qid": qa["question_id"], "doc_id": pid, "question": qa["question"],
                              "evidence": [{"start": s, "end": e} for s, e in sorted(set(spans))]})
    return docs, questions, dropped, total, [path]


_TAG = re.compile(r"<[^>]+>")
_ELEMENT = re.compile(r"^<(h[1-6]|p|li|tr|th|td|table|ul|ol|div|span)\b[^>]*>(.*?)(?:</\1>)?$", re.S | re.I)


def _strip_html(fragment: str) -> str:
    return html.unescape(_TAG.sub(" ", fragment))


def load_conditionalqa(path: pathlib.Path | None = None, full: bool = False):
    """Mặc định dev.json, chỉ câu có bằng chứng, chỉ qid/doc_id/question/evidence (TASK-76/76b, giữ nguyên).

    full=True (K1, tuần 21/12): giữ thêm `scenario`, `answers` (chuỗi đáp án), `conditions` (điều kiện đi kèm
    từng đáp án, cùng thứ tự), `answerable`, và GIỮ câu not_answerable (evidence rỗng). `question` vẫn là câu gốc;
    nơi gọi tự ghép scenario. `path` khác (train.json) để dựng tập test vì dev đã dùng hết."""
    dev_path, docs_path = path or RAW / "conditionalqa" / "dev.json", RAW / "conditionalqa" / "documents.json"
    dev = json.loads(dev_path.read_text(encoding="utf-8"))
    pages = json.loads(docs_path.read_text(encoding="utf-8"))
    by_url = {p["url"]: p for p in pages}
    docs, questions, dropped = {}, [], {}

    def drop(reason):
        dropped[reason] = dropped.get(reason, 0) + 1

    def render(page):
        lines, prev_li = [f"# {page['title']}"], False
        for el in page["contents"]:
            m = _ELEMENT.match(el.strip())
            tag = m.group(1).lower() if m else ""
            body = _strip_html(m.group(2) if m else el).strip()
            if not body:
                continue
            if tag.startswith("h"):
                # Tiêu đề trang là "#"; h1 trong nội dung là mục cấp 2, v.v.
                lines.append("#" * min(6, int(tag[1]) + 1) + " " + body)
                prev_li = False
            elif tag == "li":
                # Các ý liệt kê liền nhau cách nhau 1 dòng, không phải 1 đoạn văn.
                if prev_li:
                    lines[-1] += "\n- " + body
                else:
                    lines.append("- " + body)
                prev_li = True
            else:
                lines.append(body)
                prev_li = False
        return normalize("\n\n".join(lines))

    for q in dev:
        url = q["url"]
        if url not in by_url:
            drop("document_missing")
            continue
        if url not in docs:
            docs[url] = render(by_url[url])
        if full and q.get("not_answerable"):
            questions.append({"qid": q["id"], "doc_id": url, "question": q["question"],
                              "scenario": q.get("scenario", ""), "evidence": [], "answers": [], "conditions": [],
                              "answerable": False})
            continue
        if q.get("not_answerable") or not q.get("evidences"):
            drop("unanswerable_or_no_evidence")
            continue
        spans = [locate(docs[url], _strip_html(e)) for e in q["evidences"]]
        if any(s is None for s in spans):
            drop("evidence_not_found")
            continue
        item = {"qid": q["id"], "doc_id": url, "question": q["question"],
                "evidence": [{"start": s, "end": e} for s, e in sorted(set(spans))]}
        if full:
            # answers gốc: [[đáp án, [điều kiện dạng HTML]], ...]. Điều kiện giữ dạng chữ để chấm đúng ý.
            item.update(scenario=q.get("scenario", ""), answers=[a[0] for a in q["answers"]],
                        conditions=[[" ".join(_strip_html(c).split()) for c in a[1]] for a in q["answers"]],
                        answerable=True)
        questions.append(item)
    return docs, questions, dropped, len(dev), [dev_path, docs_path]


def load_nq():
    import pyarrow.parquet as pq

    files = sorted((RAW / "nq").glob("validation-*.parquet"))
    if len(files) != 7:
        sys.exit(f"Natural Questions: expected 7 validation shards, found {len(files)}")
    docs, questions, dropped, total = {}, [], {}, 0

    def drop(reason):
        dropped[reason] = dropped.get(reason, 0) + 1

    skip_tags = re.compile(r"^</?(h[1-6]|table|tr|td|th)\b", re.I)
    block_tags = re.compile(r"^</?(p|li|ul|ol|dl|dd|dt|div|br)\b", re.I)

    def rows():
        # Đọc từng lô nhỏ: cả tập dev giải nén ra rất lớn (HTML đầy đủ của từng trang).
        for f in files:
            for batch in pq.ParquetFile(f).iter_batches(batch_size=64,
                                                         columns=["id", "document", "question", "annotations"]):
                yield from batch.to_pylist()

    for row in rows():
        total += 1
        toks = row["document"]["tokens"]
        words, is_html = toks["token"], toks["is_html"]
        # Lấy long answer của người gán nhãn ĐẦU TIÊN có long answer.
        ann = row["annotations"]["long_answer"]
        first = next((i for i, la in enumerate(ann) if la["start_token"] >= 0), None)
        if first is None:
            drop("no_long_answer")
            continue
        la_start, la_end = ann[first]["start_token"], ann[first]["end_token"]
        if not (is_html[la_start] and words[la_start].lower().startswith("<p")):
            drop("long_answer_not_paragraph")
            continue
        # Dựng văn bản: bỏ tiêu đề mục và bảng (đăng ký: NQ là văn bản không cấu trúc), thẻ khối -> ngắt đoạn.
        out, skip_depth, la_chars = [], 0, [None, None]
        length = 0
        for i, (w, h) in enumerate(zip(words, is_html)):
            if i == la_start:
                la_chars[0] = length
            if h:
                if skip_tags.match(w):
                    skip_depth += -1 if w.startswith("</") else 1
                    skip_depth = max(skip_depth, 0)
                elif block_tags.match(w) and out and out[-1] != "\n\n":
                    out.append("\n\n")
                    length += 2
            elif skip_depth == 0:
                piece = w if not out or out[-1] == "\n\n" else " " + w
                out.append(piece)
                length += len(piece)
            if i == la_end - 1:
                la_chars[1] = length
        raw_text = "".join(out)
        text = normalize(raw_text)
        evidence = " ".join(w for w, h in zip(words[la_start:la_end], is_html[la_start:la_end]) if not h)
        hint = len(normalize(raw_text[: la_chars[0] or 0]))
        span = locate(text, evidence, hint)
        if span is None:
            drop("evidence_not_found")
            continue
        doc_id = str(row["id"])
        docs[doc_id] = text
        questions.append({"qid": doc_id, "doc_id": doc_id, "question": row["question"]["text"],
                          "evidence": [{"start": span[0], "end": span[1]}]})
    return docs, questions, dropped, total, files


MLQA_MIN_DOC_CHARS = 3000  # đăng ký 02/12: >= 3 lần size 1000, để các cách chunking có chỗ khác nhau


def load_mlqa():
    """MLQA (ACL 2020), ngữ cảnh + câu hỏi tiếng Việt, tập test. Thay UIT-ViQuAD (đăng ký bổ sung 02/12)."""
    path = RAW / "mlqa" / "MLQA_V1" / "test" / "test-context-vi-question-vi.json"
    data = json.loads(path.read_text(encoding="utf-8"))["data"]
    docs, questions, dropped, total = {}, [], {}, 0

    def drop(reason, n=1):
        dropped[reason] = dropped.get(reason, 0) + n

    for art in data:
        # Các đoạn của cùng một bài nối bằng dòng trống, không có tiêu đề (giống cách đã đăng ký cho ViQuAD).
        offsets, raw_parts, pos = [], [], 0
        for p in art["paragraphs"]:
            offsets.append(pos)
            raw_parts.append(p["context"])
            pos += len(p["context"]) + 2
        raw_text = "\n\n".join(raw_parts)
        text = normalize(raw_text)
        n_q = sum(len(p["qas"]) for p in art["paragraphs"])
        total += n_q
        if len(text) < MLQA_MIN_DOC_CHARS:
            drop("doc_shorter_than_3000_chars", n_q)
            continue
        doc_id = art["title"]
        docs[doc_id] = text
        for off, p in zip(offsets, art["paragraphs"]):
            for qa in p["qas"]:
                ans = qa["answers"][0]
                hint = len(normalize(raw_text[: off + ans["answer_start"]]))
                span = locate(text, ans["text"], hint)
                if span is None:
                    drop("evidence_not_found")
                    continue
                questions.append({"qid": qa["id"], "doc_id": doc_id, "question": qa["question"],
                                  "evidence": [{"start": span[0], "end": span[1]}]})
    return docs, questions, dropped, total, [path]


LOADERS = {"qasper": load_qasper, "conditionalqa": load_conditionalqa, "nq": load_nq, "mlqa": load_mlqa}


def sample_and_pool(questions: list[dict]) -> list[dict]:
    """200 câu (seed 42). Mỗi câu: 10 tài liệu = tài liệu của nó + 9 tài liệu khác lấy từ tài liệu CỦA MẪU
    (để không phải embedding thêm tài liệu ngoài mẫu)."""
    rng = random.Random(SEED)
    picked = sorted(questions, key=lambda q: q["qid"])
    picked = rng.sample(picked, min(SAMPLE_SIZE, len(picked)))
    sample_docs = sorted({q["doc_id"] for q in picked})
    for q in picked:
        others = [d for d in sample_docs if d != q["doc_id"]]
        q["pool"] = [q["doc_id"]] + rng.sample(others, min(POOL_DOCS - 1, len(others)))
    return picked


def extend_sample(questions: list[dict], old: list[dict], total: int) -> list[dict]:
    """TASK-76b (điểm 1-2 đã chốt): GIỮ NGUYÊN mẫu cũ `old` (câu và tập nhiễu, do sample_and_pool sinh ra như
    TASK-76), lấy thêm câu mới trong các câu hợp lệ CÒN LẠI bằng một Random(42) RIÊNG. Không lấy thẳng `total`
    câu bằng rng.sample: mẫu 400 câu seed 42 chỉ chứa 126/200 câu cũ. Câu mới bốc 9 tài liệu nhiễu theo cùng cách
    (seed 42), từ toàn bộ tài liệu của mẫu mở rộng."""
    old_ids = {q["qid"] for q in old}
    rest = sorted((q for q in questions if q["qid"] not in old_ids), key=lambda q: q["qid"])
    rng = random.Random(SEED)
    new = rng.sample(rest, min(total - len(old), len(rest)))
    all_docs = sorted({q["doc_id"] for q in old + new})
    for q in new:
        others = [d for d in all_docs if d != q["doc_id"]]
        q["pool"] = [q["doc_id"]] + rng.sample(others, min(POOL_DOCS - 1, len(others)))
    return [{**q, "sample": "task76"} for q in old] + [{**q, "sample": "new"} for q in new]


def export_task81(sample: list[dict], docs: dict) -> None:
    """Bộ câu hỏi chung cho TASK-81 (đăng ký): bài báo theo thứ tự ngẫu nhiên (seed 42), gom hết câu của từng
    bài trong mẫu Qasper, dừng khi >= 20 câu; bài làm vượt 30 thì bỏ qua bài đó."""
    rng = random.Random(SEED)
    papers = sorted({q["doc_id"] for q in sample})
    rng.shuffle(papers)
    chosen: list[dict] = []
    for pid in papers:
        group = [q for q in sample if q["doc_id"] == pid]
        if len(chosen) + len(group) > 30:
            continue
        chosen += group
        if len(chosen) >= 20:
            break
    path = HERE / "data" / "task81_qasper.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for q in chosen:
            ev = [{"start": e["start"], "end": e["end"], "text": docs[q["doc_id"]][e["start"]:e["end"]]}
                  for e in q["evidence"]]
            fh.write(json.dumps({"qid": q["qid"], "doc_id": q["doc_id"], "question": q["question"],
                                 "evidence": ev, "document": docs[q["doc_id"]]}, ensure_ascii=False) + "\n")
    print(f"  TASK-81: {len(chosen)} câu trên {len({q['doc_id'] for q in chosen})} bài -> {path.name}")


def main_task76b(names: list[str]) -> None:
    """Mẫu mở rộng cho TASK-76b -> data/prepared-76b/<bộ>/ (KHÔNG đụng data/prepared/ của TASK-76).
    Kiểm trước: mẫu 200 câu sinh lại phải TRÙNG HẲN data/prepared/<bộ>/questions.jsonl (câu và tập nhiễu)."""
    for name in names:
        docs, questions, dropped, total, files = LOADERS[name]()
        old = sample_and_pool(questions)
        prev = OUT / name / "questions.jsonl"
        if prev.exists():
            before = [json.loads(line) for line in prev.open(encoding="utf-8")]
            if [(q["qid"], q["pool"]) for q in before] != [(q["qid"], q["pool"]) for q in old]:
                sys.exit(f"{name}: mẫu 200 câu sinh lại KHÁC data/prepared/{name}/ (TASK-76); dừng.")
            print(f"{name}: mẫu 200 câu sinh lại trùng TASK-76 (câu + tập nhiễu)")
        sample = extend_sample(questions, old, TASK76B_TOTAL[name])
        needed = sorted({d for q in sample for d in q["pool"]})
        out = OUT_76B / name
        out.mkdir(parents=True, exist_ok=True)
        with (out / "docs.jsonl").open("w", encoding="utf-8") as fh:
            for d in needed:
                fh.write(json.dumps({"doc_id": d, "text": docs[d]}, ensure_ascii=False) + "\n")
        with (out / "questions.jsonl").open("w", encoding="utf-8") as fh:
            for q in sample:
                fh.write(json.dumps(q, ensure_ascii=False) + "\n")
        n_new = sum(q["sample"] == "new" for q in sample)
        lengths = sorted(len(docs[d]) for d in needed)
        report = {
            "dataset": name, "seed": SEED, "task": "76b", "questions_total": total, "questions_valid": len(questions),
            "dropped": dropped, "questions_sampled": len(sample), "questions_from_task76": len(sample) - n_new,
            "questions_new": n_new, "docs_needed": len(needed), "doc_chars_total": sum(lengths),
            "doc_chars_median": lengths[len(lengths) // 2],
            "source_sha256": {f.name: sha256(f) for f in files},
        }
        (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{name}: hợp lệ {len(questions)}, mẫu {len(sample)} ({len(sample) - n_new} cũ + {n_new} mới), "
              f"tài liệu {len(needed)}, tổng {sum(lengths):,} ký tự -> {out}")


def main(names: list[str]) -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # chạy với -I nên PYTHONIOENCODING bị bỏ qua
    if names and names[0] == "--task76b":
        main_task76b(names[1:] or list(TASK76B_TOTAL))
        return
    for name in names:
        docs, questions, dropped, total, files = LOADERS[name]()
        sample = sample_and_pool(questions)
        needed = sorted({d for q in sample for d in q["pool"]})
        out = OUT / name
        out.mkdir(parents=True, exist_ok=True)
        with (out / "docs.jsonl").open("w", encoding="utf-8") as fh:
            for d in needed:
                fh.write(json.dumps({"doc_id": d, "text": docs[d]}, ensure_ascii=False) + "\n")
        with (out / "questions.jsonl").open("w", encoding="utf-8") as fh:
            for q in sample:
                fh.write(json.dumps(q, ensure_ascii=False) + "\n")
        lengths = sorted(len(docs[d]) for d in needed)
        report = {
            "dataset": name, "seed": SEED, "questions_total": total, "questions_valid": len(questions),
            "dropped": dropped, "questions_sampled": len(sample), "docs_needed": len(needed),
            "doc_chars_total": sum(lengths), "doc_chars_median": lengths[len(lengths) // 2],
            "source_sha256": {f.name: sha256(f) for f in files},
        }
        (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{name}: gốc {total}, hợp lệ {len(questions)}, loại {dropped}, mẫu {len(sample)}, "
              f"tài liệu {len(needed)}, tổng {sum(lengths):,} ký tự")
        if name == "qasper":
            export_task81(sample, docs)


if __name__ == "__main__":
    main(sys.argv[1:] or list(LOADERS))
