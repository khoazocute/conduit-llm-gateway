"""K1 (tuần 21/12, docs/tasks/2026-12-21/tasks.md mục 2): ba kho CỐ ĐỊNH + bộ câu dev/test cho đánh giá qua sản phẩm.

Khác prepare_final.py (pool 10 tài liệu mỗi câu, đã bỏ): mỗi bộ có MỘT kho cố định = mọi tài liệu của câu dev và câu
test, mọi câu tìm trên toàn kho đó. Dev và test dùng chung kho, nên mỗi cấu hình chỉ mục chỉ nạp một lần.

  Bộ             Dev (câu đã dùng, chỉ để chọn cấu hình)              Test (câu mới, chạy MỘT lần cho bảng cuối)
  Qasper         76b 400 câu có đáp án + 83 79 câu không đáp án       N_TEST_ANS câu test v0.3 chưa dùng
                                                                      + N_TEST_UNANS câu unanswerable dev/train v0.3
  ConditionalQA  toàn bộ dev.json: có đáp án + not_answerable         train.json (tài liệu KHÁC dev): N_TEST_ANS +
                                                                      N_TEST_UNANS câu not_answerable
  MLQA (vi)      76b 400 câu + N_NEG câu âm tự tạo                    N_TEST_ANS câu chưa dùng + N_NEG câu âm tự tạo

- "Đã dùng" = mọi qid trong results/*/*.csv đã commit + task81 + câu của probe-answer-contract (prepare_final).
  Test loại theo qid VÀ theo câu chuẩn hóa (trước khi ghép tình huống/tên bài) so với tập đã dùng và dev.
- ConditionalQA: `question` = scenario + " " + câu gốc (giữ `original_question`, `scenario`); `answers` kèm
  `conditions` cùng thứ tự. Qasper giữ câu gốc: runner (eval_rag_product.py) tự ghép tên bài khi
  question_mode = "title+question".
- Câu âm MLQA TỰ TẠO: câu chưa dùng mà bài nguồn KHÔNG nằm trong kho, và không chuỗi đáp án nào (đã chuẩn hóa) xuất
  hiện trong bất kỳ tài liệu nào của kho. Đây là sàng lọc tự động: CHƯA kiểm tay căn cứ tương đương.
  `answers` = [], đáp án gốc giữ ở `removed_answers` để kiểm.

Không gọi API. Đầu ra (gitignore): data/prepared-k1/<bộ>/{dev,test}/{docs.jsonl,questions.jsonl} (docs.jsonl = cả
kho, giống nhau ở dev và test, đúng khuôn eval_rag_product.load_dataset), upload/*.txt (nạp qua API knowledge base,
backend chỉ nhận .pdf/.txt), files.json (tên file -> doc_id, khai vào manifest), report.json (SHA-256, số câu, số
token kho để dự toán embedding).

Chạy: experiments/rag/.venv/Scripts/python -I experiments/rag/prepare_k1.py
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import random
import re
import shutil
import sys
import unicodedata

sys.stdout.reconfigure(encoding="utf-8")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prepare_data as pd  # noqa: E402
from prepare_final import QASPER_DEV, QASPER_TRAIN, used_questions  # noqa: E402
from prepare_task83 import mlqa_gold, qasper_gold  # noqa: E402

OUT = HERE / "data" / "prepared-k1"
SEED = 42
N_TEST_ANS = 150
N_TEST_UNANS = 50
N_NEG = 50  # câu âm tự tạo MLQA, mỗi split
CQA_RAW = pd.RAW / "conditionalqa"
PREP_76B = HERE / "data" / "prepared-76b"
PREP_83 = HERE / "data" / "prepared-83"
MAX_FILE_BYTES = 5 * 1024 * 1024  # app.knowledge-base.max-file-bytes
MAX_FILE_NAME = 255  # KnowledgeBaseService.MAX_FILE_NAME_LENGTH
EMBED_USD_PER_M = 0.02  # text-embedding-3-small
LONG_QUESTION = 500  # RetrievalTestRequest @Size(max = 500) tại thời điểm viết


def norm_text(s: str) -> str:
    """Chuẩn hóa để so trùng câu hỏi và tìm chuỗi đáp án: NFC, chữ thường, bỏ dấu câu, gộp khoảng trắng."""
    s = unicodedata.normalize("NFC", s).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", s).split())


def read_jsonl(path: pathlib.Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def pick(cands: list[dict], n: int, rng: random.Random, what: str) -> list[dict]:
    cands = sorted(cands, key=lambda q: q["qid"])
    if len(cands) < n:
        sys.exit(f"{what}: chỉ có {len(cands)} câu ứng viên, cần {n}; dừng.")
    return rng.sample(cands, n)


def fresh(cands: list[dict], used: set[str], blocked_text: set[str]) -> list[dict]:
    return [q for q in cands if q["qid"] not in used and norm_text(q["question"]) not in blocked_text]


# ------------------------------------------------------------------------------------------------- Qasper

def build_qasper(used: set[str], used_text: set[str], rng: random.Random) -> tuple[dict, list, list, dict]:
    docs, questions, dropped, _, files = pd.load_qasper()
    raw = json.loads(files[0].read_text(encoding="utf-8"))
    gold, _ = qasper_gold(raw)
    by_qid = {q["qid"]: q for q in questions}

    dev_ids = [q["qid"] for q in read_jsonl(PREP_76B / "qasper" / "questions.jsonl")]
    dev = []
    for qid in dev_ids:
        q = dict(by_qid[qid])
        q.update(answers=gold[qid], answerable=True, group="76b")
        dev.append(q)
    for q in read_jsonl(PREP_83 / "qasper_unanswerable" / "questions.jsonl"):
        dev.append({"qid": q["qid"], "doc_id": q["doc_id"], "question": q["question"], "evidence": [],
                    "answers": [], "answerable": False, "group": "83-unanswerable"})
    for q in dev:
        if q["doc_id"] not in docs:
            sys.exit(f"qasper dev: thiếu tài liệu {q['doc_id']}")

    blocked = used_text | {norm_text(q["question"]) for q in dev}
    cand = [q for q in fresh(questions, used, blocked) if gold.get(q["qid"])]
    test = []
    for q in pick(cand, N_TEST_ANS, rng, "qasper test có đáp án"):
        test.append({**q, "answers": gold[q["qid"]], "answerable": True, "group": "new"})

    # Câu mà MỌI người gán nhãn ghi unanswerable: dev v0.3 trước (chưa ai dùng), thiếu thì train (như prepare_final).
    extra_docs, unans_src = {}, {}
    need = N_TEST_UNANS
    for split, path in (("dev", QASPER_DEV), ("train", QASPER_TRAIN)):
        split_docs, *_ = pd.load_qasper(path)
        split_raw = json.loads(path.read_text(encoding="utf-8"))
        _, unans = qasper_gold(split_raw)
        cands = [{"qid": qa["question_id"], "doc_id": pid, "question": qa["question"], "evidence": [],
                  "answers": [], "answerable": False, "group": f"unanswerable-{split}",
                  "n_annotators": len(qa["answers"])}
                 for pid, p in split_raw.items() for qa in p["qas"]
                 if qa["question_id"] in unans and pid in split_docs]
        cands = sorted(fresh(cands, used, blocked), key=lambda q: q["qid"])
        take = cands if len(cands) <= need else rng.sample(cands, need)
        test += take
        for q in take:
            extra_docs[q["doc_id"]] = split_docs[q["doc_id"]]
        unans_src[split] = {"file": path.name, "sha256": pd.sha256(path), "candidates": len(cands),
                            "taken": len(take)}
        need -= len(take)
        if need <= 0:
            break
    if need > 0:
        sys.exit(f"qasper test: thiếu {need} câu không có đáp án")
    clash = set(extra_docs) & set(docs)
    if any(extra_docs[d] != docs[d] for d in clash):
        sys.exit("qasper: cùng mã bài nhưng khác nội dung giữa test v0.3 và train-dev v0.3")
    docs = {**docs, **extra_docs}
    info = {"source": {"test_v0.3": {"file": files[0].name, "sha256": pd.sha256(files[0])},
                       "unanswerable": unans_src,
                       "dev_76b": pd.sha256(PREP_76B / "qasper" / "questions.jsonl"),
                       "dev_83_unanswerable": pd.sha256(PREP_83 / "qasper_unanswerable" / "questions.jsonl")},
            "dropped_by_loader": dropped, "test_candidates_answerable": len(cand)}
    return docs, dev, test, info


def qasper_file(doc_id: str) -> str:
    return f"{doc_id}.txt"  # eval_rag_product bỏ đuôi -> doc_id; tên bài nằm ở dòng "# ..." đầu tài liệu


# ------------------------------------------------------------------------------------------------- ConditionalQA

def cqa_question(q: dict) -> dict:
    scenario = " ".join(q.get("scenario", "").split())
    return {**q, "original_question": q["question"],
            "question": f"{scenario} {q['question']}".strip() if scenario else q["question"]}


def build_cqa(used: set[str], used_text: set[str], rng: random.Random) -> tuple[dict, list, list, dict]:
    dev_docs, dev_q, dev_drop, dev_total, dev_files = pd.load_conditionalqa(full=True)
    train_path = CQA_RAW / "train.json"
    if not train_path.exists():
        sys.exit("Thiếu data/raw/conditionalqa/train.json: xem data/README.md.")
    tr_docs, tr_q, tr_drop, tr_total, _ = pd.load_conditionalqa(train_path, full=True)

    # Dev gốc đã dùng ở TASK-76/76b: toàn bộ thành dev (có đáp án + not_answerable).
    dev = [{**cqa_question(q), "group": "dev-answerable" if q["answerable"] else "dev-not-answerable"}
           for q in dev_q]
    # Loại trùng theo câu GỐC (trước khi ghép tình huống), so với tập đã dùng và dev.
    blocked = used_text | {norm_text(q["question"]) for q in dev_q}
    cand = fresh(tr_q, used, blocked)
    ans = [q for q in cand if q["answerable"]]
    neg = [q for q in cand if not q["answerable"]]
    test = [{**cqa_question(q), "group": "train-answerable"} for q in pick(ans, N_TEST_ANS, rng, "cqa có đáp án")]
    test += [{**cqa_question(q), "group": "train-not-answerable"}
             for q in pick(neg, N_TEST_UNANS, rng, "cqa not_answerable")]
    docs = {**dev_docs, **tr_docs}
    info = {"source": {"dev": {"file": dev_files[0].name, "sha256": pd.sha256(dev_files[0])},
                       "train": {"file": train_path.name, "sha256": pd.sha256(train_path)},
                       "documents": {"file": dev_files[1].name, "sha256": pd.sha256(dev_files[1])}},
            "dropped_by_loader": {"dev": dev_drop, "train": tr_drop},
            "raw_questions": {"dev": dev_total, "train": tr_total},
            "test_candidates": {"answerable": len(ans), "not_answerable": len(neg)}}
    return docs, dev, test, info


def cqa_file(doc_id: str) -> str:
    # "https://www.gov.uk/agency-workers-your-rights" -> "agency-workers-your-rights.txt"
    path = doc_id.split("://", 1)[-1].split("/", 1)[-1].strip("/")
    return re.sub(r"[^A-Za-z0-9._-]+", "__", path) + ".txt"


# ------------------------------------------------------------------------------------------------- MLQA

def build_mlqa(used: set[str], used_text: set[str], rng: random.Random) -> tuple[dict, list, list, dict]:
    all_docs, questions, dropped, total, files = pd.load_mlqa()
    gold = mlqa_gold()
    by_qid = {q["qid"]: q for q in questions}
    dev = [{**by_qid[q["qid"]], "answers": gold[q["qid"]], "answerable": True, "group": "76b"}
           for q in read_jsonl(PREP_76B / "mlqa" / "questions.jsonl")]
    blocked = used_text | {norm_text(q["question"]) for q in dev}
    cand = [q for q in fresh(questions, used, blocked) if gold.get(q["qid"])]
    test = [{**q, "answers": gold[q["qid"]], "answerable": True, "group": "new"}
            for q in pick(cand, N_TEST_ANS, rng, "mlqa có đáp án")]

    corpus_ids = {q["doc_id"] for q in dev + test}
    docs = {d: all_docs[d] for d in corpus_ids}
    corpus_norm = [norm_text(t) for t in docs.values()]

    def absent(q: dict) -> bool:
        answers = [norm_text(a) for a in gold[q["qid"]] if norm_text(a)]
        return bool(answers) and not any(a in t for a in answers for t in corpus_norm)

    taken = {q["qid"] for q in test}
    neg_pool = [q for q in cand if q["qid"] not in taken and q["doc_id"] not in corpus_ids and gold.get(q["qid"])]
    screened = [q for q in neg_pool if absent(q)]
    negs = pick(screened, 2 * N_NEG, rng, "mlqa câu âm")

    def negative(q: dict, split: str) -> dict:
        return {"qid": q["qid"], "doc_id": q["doc_id"], "question": q["question"], "evidence": [], "answers": [],
                "answerable": False, "removed_answers": gold[q["qid"]], "group": f"negative-self-made-{split}",
                "manual_check": "pending"}

    dev += [negative(q, "dev") for q in negs[:N_NEG]]
    test += [negative(q, "test") for q in negs[N_NEG:]]
    info = {"source": {"test_vi": {"file": files[0].name, "sha256": pd.sha256(files[0])},
                       "dev_76b": pd.sha256(PREP_76B / "mlqa" / "questions.jsonl")},
            "dropped_by_loader": dropped, "raw_questions": total,
            "test_candidates_answerable": len(cand),
            "negatives": {"article_outside_corpus": len(neg_pool), "answer_absent_from_corpus": len(screened),
                          "taken": 2 * N_NEG, "screen": "chuỗi đáp án chuẩn hóa không có trong tài liệu nào của kho",
                          "manual_check": "chưa làm"}}
    return docs, dev, test, info


_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def mlqa_file(doc_id: str) -> str:
    return _BAD_NAME.sub("_", doc_id).strip(" .") + ".txt"  # tên bài Wikipedia = tên tài liệu thật


# ------------------------------------------------------------------------------------------------- ghi và kiểm

def token_counter():
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")  # tokenizer của text-embedding-3-small
        return lambda s: len(enc.encode(s)), "cl100k_base"
    except Exception:  # không có cache tokenizer: ước theo ký tự
        return lambda s: (len(s) + 3) // 4, "chars/4 (ước lượng)"


def check(name: str, docs: dict, dev: list, test: list, used: set[str], used_text: set[str]) -> None:
    dev_ids, test_ids = {q["qid"] for q in dev}, {q["qid"] for q in test}
    problems = []
    if len(dev_ids) != len(dev) or len(test_ids) != len(test):
        problems.append("trùng qid trong một split")
    if dev_ids & test_ids:
        problems.append(f"{len(dev_ids & test_ids)} qid vừa dev vừa test")
    if test_ids & used:
        problems.append(f"{len(test_ids & used)} câu test đã dùng trước đây")
    base = lambda q: norm_text(q.get("original_question", q["question"]))  # noqa: E731
    if {base(q) for q in test} & ({base(q) for q in dev} | used_text):
        problems.append("câu test trùng chữ với dev hoặc câu đã dùng")
    for q in dev + test:
        in_corpus = q["doc_id"] in docs
        if q["group"].startswith("negative-self-made"):
            if in_corpus:
                problems.append(f"câu âm {q['qid']} có bài nguồn trong kho")
            continue
        if not in_corpus:
            problems.append(f"{q['qid']}: thiếu tài liệu {q['doc_id']}")
            continue
        for ev in q["evidence"]:
            if not (0 <= ev["start"] < ev["end"] <= len(docs[q["doc_id"]])):
                problems.append(f"{q['qid']}: bằng chứng ngoài tài liệu")
        if q["answerable"] and not q["evidence"]:
            problems.append(f"{q['qid']}: có đáp án nhưng không có bằng chứng")
    if problems:
        sys.exit(f"{name}: " + "; ".join(problems[:10]))


def write(name: str, docs: dict, dev: list, test: list, info: dict, file_of, count_tokens, tokenizer) -> dict:
    base = OUT / name
    if base.exists():
        shutil.rmtree(base)
    files = {}
    for doc_id in sorted(docs):
        fname = file_of(doc_id)
        if fname in files:
            sys.exit(f"{name}: hai tài liệu cùng tên file {fname}")
        if len(fname) > MAX_FILE_NAME:
            sys.exit(f"{name}: tên file quá dài {fname[:40]}…")
        files[fname] = doc_id
    up = base / "upload"
    up.mkdir(parents=True)
    for fname, doc_id in files.items():
        data = docs[doc_id].encode("utf-8")
        if len(data) > MAX_FILE_BYTES:
            sys.exit(f"{name}: {fname} lớn hơn 5 MB")
        (up / fname).write_bytes(data)
    (base / "files.json").write_text(json.dumps(files, ensure_ascii=False, indent=1), encoding="utf-8")

    split_info = {}
    for split, qs in (("dev", dev), ("test", test)):
        d = base / split
        d.mkdir()
        with (d / "docs.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
            for doc_id in sorted(docs):
                fh.write(json.dumps({"doc_id": doc_id, "text": docs[doc_id]}, ensure_ascii=False) + "\n")
        with (d / "questions.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
            for q in sorted(qs, key=lambda q: q["qid"]):
                fh.write(json.dumps({**q, "split": split}, ensure_ascii=False) + "\n")
        lengths = [len(q["question"]) for q in qs]
        split_info[split] = {
            "questions": len(qs), "answerable": sum(q["answerable"] for q in qs),
            "not_answerable": sum(not q["answerable"] for q in qs),
            "groups": dict(collections.Counter(q["group"] for q in qs)),
            "docs_with_questions": len({q["doc_id"] for q in qs if q["doc_id"] in docs}),
            "question_chars_max": max(lengths), f"question_over_{LONG_QUESTION}": sum(n > LONG_QUESTION for n in lengths),
            "questions_sha256": pd.sha256(d / "questions.jsonl")}
    dev_docs = {q["doc_id"] for q in dev if q["doc_id"] in docs}
    test_docs = {q["doc_id"] for q in test if q["doc_id"] in docs}
    tokens = sum(count_tokens(t) for t in docs.values())
    report = {"dataset": name, "seed": SEED, **info, "corpus": {
        "docs": len(docs), "docs_dev_only": len(dev_docs - test_docs), "docs_test_only": len(test_docs - dev_docs),
        "docs_shared_dev_test": len(dev_docs & test_docs), "chars": sum(len(t) for t in docs.values()),
        "tokens": tokens, "tokenizer": tokenizer,
        "embed_usd_per_full_index": round(tokens * EMBED_USD_PER_M / 1e6, 4),
        "docs_sha256": pd.sha256(base / "dev" / "docs.jsonl")}, **split_info}
    (base / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


BUILDERS = {"qasper": (build_qasper, qasper_file), "conditionalqa": (build_cqa, cqa_file),
            "mlqa": (build_mlqa, mlqa_file)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("datasets", nargs="*", help=f"mặc định cả ba: {', '.join(BUILDERS)}")
    args = ap.parse_args()
    args.datasets = args.datasets or list(BUILDERS)
    if set(args.datasets) - set(BUILDERS):
        ap.error(f"bộ lạ: {set(args.datasets) - set(BUILDERS)}")
    used, used_text_raw, _ = used_questions()
    used_text = {norm_text(t) for t in used_text_raw}
    print(f"Câu đã dùng (file đã commit): {len(used)} qid, {len(used_text)} câu theo chữ")
    count_tokens, tokenizer = token_counter()
    for name in args.datasets:
        build, file_of = BUILDERS[name]
        docs, dev, test, info = build(used, used_text, random.Random(SEED))
        # Cùng một luật cho cả ba bộ: kho = tài liệu của câu dev và test (trừ bài nguồn của câu âm tự tạo).
        docs = {d: docs[d] for d in sorted({q["doc_id"] for q in dev + test
                                             if not q["group"].startswith("negative-self-made")})}
        check(name, docs, dev, test, used, used_text)
        r = write(name, docs, dev, test, info, file_of, count_tokens, tokenizer)
        c = r["corpus"]
        print(f"{name}: kho {c['docs']} tài liệu ({c['docs_shared_dev_test']} dùng chung dev/test), "
              f"{c['tokens']:,} token ~ {c['embed_usd_per_full_index']} USD/lần lập chỉ mục")
        for split in ("dev", "test"):
            s = r[split]
            print(f"  {split}: {s['questions']} câu ({s['answerable']} có đáp án, {s['not_answerable']} không), "
                  f"dài nhất {s['question_chars_max']} ký tự, {s[f'question_over_{LONG_QUESTION}']} câu > "
                  f"{LONG_QUESTION}, sha256 {s['questions_sha256'][:12]}…")


if __name__ == "__main__":
    main()
