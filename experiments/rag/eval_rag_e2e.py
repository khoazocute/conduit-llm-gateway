"""TASK-83: đánh giá RAG đầu-cuối bằng chỉ số chuẩn (bản đăng ký ở docs/tasks/2026-11-16/log-hung.md, mục 06/12).

Với mỗi câu hỏi và mỗi cấu hình chunking (cùng ngân sách 5.000 ký tự ngữ cảnh): xếp hạng đoạn trong pool 10 tài liệu
bằng embedding, lấy đoạn theo quy tắc ngân sách của TASK-76b, dựng prompt đúng khuôn ReferenceContext (hardened) của
sản phẩm (đọc thẳng từ ReferenceContext.java), cho gpt-4o-mini trả lời, rồi chấm:
  - Answer F1 theo token (chính) và Exact Match (SQuAD, Rajpurkar 2016; Answer-F1 của Qasper, Dasigi 2021)
  - Answer Recall và Gold-in-answer (thêm 24/12, mô tả, không tham gia luật quyết định của TASK-83)
  - Context Recall (bằng chứng nằm trong ngữ cảnh), Context Precision@k, tỷ lệ ký tự hữu ích
  - Negative Rejection (câu không trả lời được) và tỷ lệ từ chối nhầm (câu trả lời được)
  - Faithfulness, Answer Relevancy kiểu RAGAS (Es 2024) trên tập con (LLM chấm, chỉ mô tả, không dùng để quyết định)
  - token vào, token ra, chi phí LLM
Không dùng LLM làm trọng tài cho chỉ số quyết định (D10).

Sửa đổi 12/12 (đăng ký ở docs/tasks/2026-12-07/log-hung.md, ghi trước khi chạy): prompt khung đúng sản phẩm;
thêm ba nhánh lọc liên quan trên fixed-1000 (từng đoạn 0,67, cổng top-1 0,67, cổng top-1 0,73); xuất 30 câu kiểm tay.
Sửa đổi 12/12 lần 2 (cùng file): hợp đồng trả lời với dòng STATUS như sản phẩm, max_tokens 1024, không ép câu từ chối;
từ chối = trạng thái INSUFFICIENT_EVIDENCE sau cùng luật kiểm tra với AnswerContract.java.

Script này KHÔNG đi qua pipeline của sản phẩm: nó dựng lại prompt và luật đọc trạng thái. Các khác biệt còn lại được liệt
kê trong bản đăng ký; không được gọi kết quả là "đo trên đúng sản phẩm".

Chế độ: --mode fake (0 USD, kiểm logic) | count (ước lượng, không gọi LLM) | real (gọi API, cần xác nhận chi phí).
Cache LLM: cache/llm.sqlite (khóa = băm yêu cầu), nên chạy lại hoặc --resume không tốn thêm tiền cho phần đã có.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import os
import pathlib
import random
import re
import sqlite3
import string
import threading
import sys
import time
import unicodedata
import urllib.error
import urllib.request

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from eval_chunking import PRICE_PER_MTOK, Embedder, chunk, paired_bootstrap, write_csv  # noqa: E402
from eval_chunking_size import budget_recall, params_for  # noqa: E402
from validate_relevance_gate import apply_filter  # noqa: E402

REFERENCE_CONTEXT_JAVA = (HERE.parents[1] / "backend-gateway" / "src" / "main" / "java" / "com" / "conduit"
                          / "backendgateway" / "rag" / "ReferenceContext.java")


def java_text_block(source: str, name: str) -> str:
    """Giá trị của `name = \"\"\"...\"\"\"` trong mã Java (bỏ thụt lề chung, nối dòng kết thúc bằng gạch chéo ngược)."""
    m = re.search(r'\b' + name + r' = """[ \t]*\n(.*?)(?<!\\)"""', source, re.S)
    if not m:
        raise ValueError(f"text block {name} not found")
    raw = m.group(1).split("\n")
    indent = min(len(x) - len(x.lstrip(" ")) for i, x in enumerate(raw) if x.strip() or i == len(raw) - 1)
    text = "\n".join(x[indent:].rstrip() for x in raw)
    return text.replace("\\\n", "").replace('\\"', '"')


def product_prompt() -> dict:
    """Các chuỗi prompt của sản phẩm, đọc thẳng từ ReferenceContext.java để thí nghiệm không lệch sản phẩm."""
    src = REFERENCE_CONTEXT_JAVA.read_text(encoding="utf-8")
    phrase = re.search(r'\bNO_DOC_PHRASE = "([^"]+)";', src).group(1)
    suffix = re.search(r'return NO_RELEVANT_CONTEXT \+ "((?:[^"\\]|\\.)*)"', src).group(1)
    return {"header": java_text_block(src, "HEADER_HARDENED"), "closing": java_text_block(src, "CLOSING"),
            "contract": java_text_block(src, "ANSWER_CONTRACT"),
            "no_doc_phrase": phrase, "no_relevant": java_text_block(src, "NO_RELEVANT_CONTEXT").replace("%s", phrase),
            "low_suffix": suffix.replace("\\n", "\n")}


PRODUCT = product_prompt()
NO_DOC_PHRASE = PRODUCT["no_doc_phrase"]

DATA = HERE / "data" / "prepared-83"
DATASETS = ["qasper", "mlqa"]          # có đáp án; quyết định dùng hai bộ này gộp
UNANSWERABLE = "qasper_unanswerable"   # Negative Rejection
BUDGET = 5000                          # ký tự ngữ cảnh, bằng 5 đoạn fixed-1000 của sản phẩm hiện tại
MAX_CHUNKS = 20
JUDGE_N = 100                          # số câu trả lời được/bộ được chấm Faithfulness và Answer Relevancy
MODEL = "gpt-4o-mini"
LLM_PRICE_IN, LLM_PRICE_OUT = 0.15, 0.60  # USD / 1 triệu token, gpt-4o-mini
BASELINE = "fixed-1000"
CONFIGS = {
    "fixed-1000": ("fixed", params_for("fixed", 1000)),
    "structure-300": ("structure", params_for("structure", 300)),
    "structure-500": ("structure", params_for("structure", 500)),
    "structure-1000": ("structure", params_for("structure", 1000)),
}
TIE_ORDER = ["structure-1000", "structure-500", "structure-300"]  # hòa: đoạn lớn hơn (ít đoạn hơn) trước
FILTER_ARMS = {                        # trên fixed-1000: (ngưỡng cosine, ngưỡng chỉ làm cổng)
    "fixed-1000+chunk0.67": (0.67, False),
    "fixed-1000+gate0.67": (0.67, True),
    "fixed-1000+gate0.73": (0.73, True),
}
CURRENT_ARM, GATE_ARMS = "fixed-1000+chunk0.67", ["fixed-1000+gate0.73", "fixed-1000+gate0.67"]
MAX_NEGATIVE_REJECTION_DROP = 0.05
REVIEW_PER_SET, REVIEW_SEED = 15, 42

# Lượt system = `instructions` của agent thí nghiệm (cấu hình agent hợp lệ, không phải prompt riêng của sản phẩm).
# Không có lời dặn từ chối: luật trả lời và trạng thái đến từ prompt của sản phẩm.
SYSTEM = "Trả lời cùng ngôn ngữ với câu hỏi, ngắn gọn (một cụm từ hoặc một câu)."
ANSWER_MAX_TOKENS = 1024    # như app.chat.max-tokens của sản phẩm (CHAT_MAX_TOKENS)
# Như ReferenceContext.java: FRAME_TAG và WHITESPACE (\s của Java + khoảng trắng không ngắt).
_FRAME = re.compile(r"(?i)<\s*/?\s*(reference_context|excerpt|user_memory|web_result)\b[^>]*>?")
_FAKE_TOKEN = re.compile(
    r"(?i:<\|\s*(?:im_start|im_end|system|user|assistant|endoftext|begin_of_text|end_of_text|eot_id"
    r"|start_header_id|end_header_id)\s*\|>)|\[/?INST\]|<</?SYS>>")
_WS = re.compile(r"[ \t\n\x0b\f\r\xa0]")


def excerpt_block(chunks: list[tuple[str, int, str]]) -> str:
    """Giống ReferenceContext.excerpts(chunks, hardened=true): khung dữ liệu, chưa có hợp đồng trả lời."""
    out = [PRODUCT["header"], "\n<reference_context>\n"]
    for src, idx, text in chunks:
        body = _WS.sub("ˆ", _FAKE_TOKEN.sub("[tag removed]", _FRAME.sub("[tag removed]", text)))
        out.append(f'<excerpt source="{src}" index="{idx}">\n{body}\n</excerpt>\n')
    out.append("</reference_context>\n" + PRODUCT["closing"])
    return "".join(out)


def reference_context(chunks: list[tuple[str, int, str]]) -> str:
    """chunks: (nguồn, số đoạn, văn bản). Giống ReferenceContext.format(chunks, hardened=true)."""
    return excerpt_block(chunks) + "\n" + PRODUCT["contract"]


def no_relevant_context(low: list[tuple[str, int, str]]) -> str:
    """Giống ReferenceContext.noRelevant: hướng dẫn từ chối, kèm tối đa 2 đoạn gần nhất."""
    if not low:
        return PRODUCT["no_relevant"]
    return PRODUCT["no_relevant"] + PRODUCT["low_suffix"] + excerpt_block(low[:2])


# ---------------------------------------------------------------------------------------------
# Chỉ số chuỗi (SQuAD)
# ---------------------------------------------------------------------------------------------
_ART = re.compile(r"\b(a|an|the)\b")


def normalize_answer(s: str) -> str:
    s = unicodedata.normalize("NFC", s).lower()
    s = "".join(ch for ch in s if ch not in set(string.punctuation) and unicodedata.category(ch)[0] != "P")
    s = _ART.sub(" ", s)
    return " ".join(s.split())


def f1_em(pred: str, golds: list[str]) -> tuple[float, float]:
    p = normalize_answer(pred).split()
    best_f1, best_em = 0.0, 0.0
    for g in golds:
        gt = normalize_answer(g).split()
        best_em = max(best_em, float(p == gt))
        common = collections.Counter(p) & collections.Counter(gt)
        n = sum(common.values())
        if n == 0:
            continue
        pr, rc = n / len(p), n / len(gt)
        best_f1 = max(best_f1, 2 * pr * rc / (pr + rc))
    return best_f1, best_em


def answer_recall(pred: str, golds: list[str]) -> float:
    """Tỷ lệ token đáp án chuẩn có trong câu trả lời (đếm cả lặp), lấy max qua các đáp án.
    Không phạt câu trả lời dài, nên phải đọc cạnh F1. Đáp án rỗng sau chuẩn hóa bị bỏ qua."""
    p = collections.Counter(normalize_answer(pred).split())
    best = 0.0
    for g in golds:
        gt = normalize_answer(g).split()
        if gt:
            best = max(best, sum((p & collections.Counter(gt)).values()) / len(gt))
    return best


def gold_in_answer(pred: str, golds: list[str]) -> int:
    """1 nếu dãy token chuẩn hóa của một đáp án nằm liên tục trong câu trả lời (khớp trọn token, không khớp
    chuỗi con trong một token). Không xét nghĩa: "không phải X" vẫn tính là chứa X."""
    p = " " + " ".join(normalize_answer(pred).split()) + " "
    return int(any(g and " " + g + " " in p for g in map(normalize_answer, golds)))


def is_refusal(answer: str) -> bool:
    """Giống ReferenceContext.isRefusal: câu trả lời mở đầu bằng NO_DOC_PHRASE."""
    start = answer.strip().lstrip("\"'*_>“”‘’ ")
    return unicodedata.normalize("NFC", start).startswith(NO_DOC_PHRASE[:-1])


_STATUS_EXACT = re.compile(r"STATUS: (ANSWERED|PARTIAL|INSUFFICIENT_EVIDENCE)")
_STATUS_MALFORMED = re.compile(r"[*_`> \t]*STATUS[*_` \t]*:.*(?i:ANSWERED|PARTIAL|INSUFFICIENT).*")

_STATUS_INLINE = re.compile(r"(.*[.!?\u2026])[ \t]+STATUS: (ANSWERED|PARTIAL|INSUFFICIENT_EVIDENCE)")


def resolve_answer(raw: str, grounded: bool | None) -> tuple[str, str | None, bool | None]:
    """Bản Python của AnswerContract.resolve -> (nội dung đã bỏ dòng trạng thái, status, grounded).
    Ca test dùng chung: backend-gateway/src/test/resources/answer-contract-cases.json."""
    content = (raw or "").strip()
    head, sep, last = content.rpartition("\n")
    last = last.strip()
    exact = _STATUS_EXACT.fullmatch(last)
    declared = exact.group(1) if exact else None
    truncated = last.startswith("STATUS") and any(
        f"STATUS: {s}".startswith(last) for s in ("ANSWERED", "PARTIAL", "INSUFFICIENT_EVIDENCE"))
    inline = _STATUS_INLINE.fullmatch(last)
    if declared or _STATUS_MALFORMED.fullmatch(last) or truncated:
        content = head.strip()
    elif inline:
        declared = inline.group(2)
        content = (head + sep + inline.group(1)).strip()
    if not content:
        return NO_DOC_PHRASE, "INSUFFICIENT_EVIDENCE", False
    if declared == "INSUFFICIENT_EVIDENCE" or is_refusal(content):
        return content, "INSUFFICIENT_EVIDENCE", False
    if grounded is False:
        return content, (None if declared == "ANSWERED" else "UNKNOWN"), None
    if declared is None:
        return content, "UNKNOWN", None
    return content, declared, grounded


# Câu "trông như từ chối" nhưng không đúng câu chuẩn: chỉ để liệt kê cho người xem, không đổi điểm.
_SOFT_REFUSAL = re.compile(
    r"(?i)(không (có|tìm thấy|đề cập|nêu|cung cấp|rõ)|tài liệu không|not (mentioned|specified|provided|stated)|"
    r"no information|does not (mention|specify|state|provide))")


# ---------------------------------------------------------------------------------------------
# LLM có cache
# ---------------------------------------------------------------------------------------------
class CacheMiss(RuntimeError):
    """Chế độ offline thiếu kết quả trong cache: dừng, không bao giờ tự gọi API."""


class LLM:
    def __init__(self, mode: str, cache_path: pathlib.Path):
        self.mode = mode
        self.calls = self.cached = 0
        self.tokens_in = self.tokens_out = 0
        self.db = sqlite3.connect(cache_path, check_same_thread=False)
        self.lock = threading.Lock()
        # Chỉ ảnh hưởng lượt gọi thật, không nằm trong khóa cache: trường gửi thêm và hai móc để đếm ngân sách.
        self.extra_body: dict = {}
        self.on_attempt = self.on_response = None
        self.max_attempts = 4    # 1 = lỗi là dừng, không gửi lại
        self.db.execute("CREATE TABLE IF NOT EXISTS llm (key TEXT PRIMARY KEY, resp TEXT NOT NULL)")

    @staticmethod
    def request(messages: list[dict], max_tokens: int = 150, json_mode: bool = False) -> tuple[str, dict]:
        body = {"model": MODEL, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest(), body

    def has(self, key: str) -> bool:
        with self.lock:
            return self.db.execute("SELECT 1 FROM llm WHERE key=?", (key,)).fetchone() is not None

    def complete(self, messages: list[dict], max_tokens: int = 150, json_mode: bool = False) -> dict:
        """Trả {content, prompt_tokens, completion_tokens, seconds}. Cache theo (model, messages, max_tokens)."""
        key, body = self.request(messages, max_tokens, json_mode)
        with self.lock:
            row = self.db.execute("SELECT resp FROM llm WHERE key=?", (key,)).fetchone()
        if row:
            self.cached += 1
            return json.loads(row[0])
        if self.mode in ("offline", "count"):
            raise CacheMiss(f"Không có trong cache LLM (chế độ {self.mode}): {key[:12]}")
        if self.mode == "fake":
            text = messages[-1]["content"]
            fake = '{"statements":[{"s":"x","v":1}],"questions":["q1","q2","q3"],"noncommittal":0}' if json_mode \
                else " ".join(text.split()[:6])
            return {"content": fake, "prompt_tokens": 0, "completion_tokens": 0, "seconds": 0.0}
        base = os.environ.get("LITELLM_BASE_URL", "http://localhost:4000/v1").rstrip("/")
        auth = os.environ.get("LITELLM_MASTER_KEY")
        if not auth:
            sys.exit("LITELLM_MASTER_KEY is not set")
        for attempt in range(self.max_attempts):
            if self.on_attempt:
                self.on_attempt(body)       # có thể dừng chương trình trước khi gửi
            req = urllib.request.Request(f"{base}/chat/completions",
                                         data=json.dumps(body | self.extra_body).encode(), method="POST",
                                         headers={"Content-Type": "application/json", "Authorization": f"Bearer {auth}"})
            t0 = time.perf_counter()
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    payload = json.loads(resp.read())
                    headers = resp.headers
                if self.on_response:
                    self.on_response(body, headers, payload.get("usage") or {})
                break
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                if isinstance(exc, urllib.error.HTTPError) and 400 <= exc.code < 500 and exc.code != 429:
                    sys.exit(f"LLM request rejected (HTTP {exc.code}: {exc.read()[:300]!r}); stopping. Cache kept.")
                if attempt == self.max_attempts - 1:
                    sys.exit(f"LLM request failed {self.max_attempts} time(s) ({exc}); stopping. Cache kept, re-run to resume.")
                time.sleep(2 * (attempt + 1))
        usage = payload.get("usage") or {}
        out = {"content": payload["choices"][0]["message"]["content"] or "",
               "prompt_tokens": usage.get("prompt_tokens", 0), "completion_tokens": usage.get("completion_tokens", 0),
               "seconds": time.perf_counter() - t0}
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO llm (key, resp) VALUES (?, ?)", (key, json.dumps(out)))
            self.db.commit()
            self.calls += 1
            self.tokens_in += out["prompt_tokens"]
            self.tokens_out += out["completion_tokens"]
        return out


def build_messages(question: str, ctx: str) -> list[dict]:
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": ctx},
            {"role": "user", "content": question}]


FAITH_PROMPT = (
    "Given a question, an answer and a context, break the answer into atomic statements. For each statement, "
    "verdict 1 if it can be directly inferred from the context, otherwise 0. Reply JSON: "
    '{"statements":[{"s":"...","v":0}]}.\n\nQuestion: %s\nAnswer: %s\n\nContext:\n%s'
)
RELEV_PROMPT = (
    "Generate 3 questions that the following answer would be a good reply to, in the same language as the answer. "
    "Also set noncommittal=1 if the answer is evasive, vague or says it does not know, else 0. Reply JSON: "
    '{"questions":["...","...","..."],"noncommittal":0}.\n\nAnswer: %s'
)


# ---------------------------------------------------------------------------------------------
def load(name: str):
    base = DATA / name
    docs = {}
    for line in open(base / "docs.jsonl", encoding="utf-8"):
        d = json.loads(line)
        docs[d["doc_id"]] = d["text"]
    questions = [json.loads(line) for line in open(base / "questions.jsonl", encoding="utf-8")]
    return docs, questions


def select(ranked, budget: int):
    """Quy tắc ngân sách của TASK-76b: luôn lấy đoạn đầu, dừng hẳn khi đoạn kế làm tổng vượt ngân sách."""
    picked, total = [], 0
    for item in ranked[:MAX_CHUNKS]:
        if picked and total + item["len"] > budget:
            break
        picked.append(item)
        total += item["len"]
    return picked


def overlap_with_evidence(item, q) -> int:
    if item["doc"] != q["doc_id"]:
        return 0
    return sum(max(0, min(item["end"], ev["end"]) - max(item["start"], ev["start"])) for ev in q["evidence"])


def make_row(cname: str, name: str, answerable: bool, idx: int, job, res, judged_arm: bool) -> dict:
    q, kept, _ctx, _ranked = job
    # Như sản phẩm: chấm trên câu đã bỏ dòng STATUS; không có đoạn nào qua lọc thì grounded = False.
    ans, status, _ = resolve_answer(res["content"], bool(kept))
    refused = status == "INSUFFICIENT_EVIDENCE"
    row = {"dataset": name, "config": cname, "qid": q["qid"], "answerable": answerable, "answer": ans,
           "status": status or "NO_DOCUMENT_ANSWER",
           "refused": refused, "soft_refusal": bool(not refused and _SOFT_REFUSAL.search(ans)),
           "gated": int(not kept), "n_chunks": len(kept), "context_chars": sum(it["len"] for it in kept),
           "prompt_tokens": res["prompt_tokens"], "completion_tokens": res["completion_tokens"],
           "llm_seconds": round(res["seconds"], 3)}
    if answerable:
        f1, em = f1_em(ans, q["answers"])
        ov = [overlap_with_evidence(it, q) for it in kept]
        spans = [(it["doc"], it["start"], it["end"], it["len"]) for it in kept]
        row.update({"f1": round(f1, 4), "em": em,
                    "answer_recall": round(answer_recall(ans, q["answers"]), 4),
                    "gold_in_answer": gold_in_answer(ans, q["answers"]),
                    "ctx_recall": round(budget_recall(spans, q, 10 ** 9), 4) if kept else 0.0,
                    "ctx_precision": round(sum(o > 0 for o in ov) / len(kept), 4) if kept else None,
                    "useful_char_ratio": round(min(1.0, sum(ov) / max(1, sum(it["len"] for it in kept))), 4)
                    if kept else None,
                    "judged": judged_arm and idx < JUDGE_N})
    return row


def filtered_job(job, distances: list[float], threshold: float, gate_only: bool):
    """Áp module filter_relevance lên danh sách đã cắt ngân sách (đúng thứ tự sản phẩm: retrieve rồi lọc)."""
    q, picked, _ctx, ranked = job
    kept = [picked[i] for i in apply_filter(distances, threshold, gate_only)]
    triples = lambda items: [(it["doc"], it["index"], it["text"]) for it in items]  # noqa: E731
    ctx = reference_context(triples(kept)) if kept else no_relevant_context(triples(picked[:2]))
    return q, kept, ctx, ranked


def run(args):
    embedder = Embedder("fake" if args.mode == "fake" else ("count" if args.mode == "count" else "real"),
                        pathlib.Path(args.cache))
    llm = LLM(args.mode, pathlib.Path(args.llm_cache))
    rows, tokens_log, est, contexts = [], [], {"in": 0, "out": 0, "judge_calls": 0, "calls": 0}, {}
    seen: set[str] = set()
    sets = [(n, True) for n in DATASETS] + [(UNANSWERABLE, False)]

    def answer(cname, name, answerable, jobs, judged_arm):
        if args.mode == "count":
            for q, _kept, ctx, _ranked in jobs:
                key, _ = LLM.request(build_messages(q["question"], ctx), ANSWER_MAX_TOKENS)
                if key in seen or llm.has(key):
                    continue
                seen.add(key)
                est["calls"] += 1
                est["in"] += embedder.tokens(ctx) + embedder.tokens(SYSTEM) + embedder.tokens(q["question"]) + 12
                est["out"] += 33    # câu ngắn + dòng STATUS
            if answerable and judged_arm:
                est["judge_calls"] += min(JUDGE_N, len(jobs)) * 2
            return
        with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
            results = list(pool.map(
                lambda j: llm.complete(build_messages(j[0]["question"], j[2]), ANSWER_MAX_TOKENS), jobs))
        mine = [make_row(cname, name, answerable, i, j, r, judged_arm)
                for i, (j, r) in enumerate(zip(jobs, results))]
        rows.extend(mine)
        if answerable and judged_arm:
            judge(llm, embedder, list(zip(mine, jobs)), args.workers)

    for name, answerable in sets:
        docs, questions = load(name)
        if args.max_q:
            questions = questions[:args.max_q]
        print(f"\n== {name}: {len(questions)} câu, {len(docs)} tài liệu")
        q_vecs = embedder([q["question"] for q in questions])
        for cname, (method, params) in CONFIGS.items():
            chunks_by_doc = {d: chunk(t, method, params) for d, t in docs.items()}
            all_chunks = [(d, c) for d, cs in chunks_by_doc.items() for c in cs]
            before = embedder.needed_tokens
            vecs = embedder([c.text for _, c in all_chunks])
            tokens_log.append({"dataset": name, "config": cname, "chunks": len(all_chunks),
                               "embed_tokens_full": sum(embedder.tokens(c.text) for _, c in all_chunks),
                               "embed_tokens_uncached": embedder.needed_tokens - before})
            print(f"  {cname:15} {len(all_chunks):6} đoạn")
            mat = np.vstack(vecs).astype(np.float32)
            mat /= np.linalg.norm(mat, axis=1, keepdims=True)
            rows_of = {}
            for i, (d, _) in enumerate(all_chunks):
                rows_of.setdefault(d, []).append(i)
            meta = [{"doc": d, "start": c.start_char, "end": c.end_char, "len": len(c.text), "text": c.text,
                     "index": c.index} for d, c in all_chunks]
            jobs, distances = [], []
            for q, qv in zip(questions, q_vecs):
                rs = [r for d in q["pool"] for r in rows_of.get(d, [])]
                sims = mat[rs] @ (qv / np.linalg.norm(qv))
                order = np.argsort(-sims, kind="stable")
                ranked = [meta[rs[i]] for i in order]
                picked = select(ranked, BUDGET)
                ctx = reference_context([(it["doc"], it["index"], it["text"]) for it in picked])
                jobs.append((q, picked, ctx, ranked))
                distances.append([float(1.0 - sims[i]) for i in order[:len(picked)]])
            answer(cname, name, answerable, jobs, judged_arm=True)
            if cname == BASELINE:
                for q, picked, ctx, _ in jobs:
                    contexts[(name, q["qid"])] = (q["question"], "\n---\n".join(it["text"] for it in picked))
                for arm, (threshold, gate_only) in FILTER_ARMS.items():
                    answer(arm, name, answerable,
                           [filtered_job(j, d, threshold, gate_only) for j, d in zip(jobs, distances)],
                           judged_arm=False)
    return rows, tokens_log, est, embedder, llm, contexts


def judge(llm: LLM, embedder: Embedder, pairs, workers: int) -> None:
    """Faithfulness và Answer Relevancy (RAGAS) trên câu được đánh dấu judged và không bị từ chối."""
    todo = [(r, j) for r, j in pairs if r.get("judged") and not r["refused"] and r["answer"]]

    def faith(item):
        r, (q, picked, ctx, _) = item
        text = "\n---\n".join(it["text"] for it in picked)
        out = llm.complete([{"role": "user", "content": FAITH_PROMPT % (q["question"], r["answer"], text)}],
                           max_tokens=400, json_mode=True)
        try:
            st = json.loads(out["content"])["statements"]
            return sum(int(s["v"]) for s in st) / len(st) if st else None
        except (ValueError, KeyError, TypeError, ZeroDivisionError):
            return None

    def relev(item):
        r, (q, *_rest) = item
        out = llm.complete([{"role": "user", "content": RELEV_PROMPT % r["answer"]}], max_tokens=200, json_mode=True)
        try:
            data = json.loads(out["content"])
            if int(data.get("noncommittal", 0)):
                return 0.0
            gen = [g for g in data["questions"] if isinstance(g, str) and g.strip()]
            if not gen:
                return None
            vs = embedder([q["question"]] + gen)
            vs = [v / np.linalg.norm(v) for v in vs]
            return float(np.mean([vs[0] @ v for v in vs[1:]]))
        except (ValueError, KeyError, TypeError):
            return None

    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        fs = list(pool.map(faith, todo))
        rs = list(pool.map(relev, todo))
    for (r, _), f, v in zip(todo, fs, rs):
        r["faithfulness"] = None if f is None else round(f, 4)
        r["answer_relevancy"] = None if v is None else round(v, 4)


def summarise(rows: list[dict]) -> tuple[list[dict], dict]:
    summary = []
    for cname in list(CONFIGS) + list(FILTER_ARMS):
        for ds in DATASETS + ["answerable_all", UNANSWERABLE]:
            if ds == "answerable_all":
                sel = [r for r in rows if r["config"] == cname and r["answerable"]]
            else:
                sel = [r for r in rows if r["config"] == cname and r["dataset"] == ds]
            if not sel:
                continue
            m = lambda k: round(float(np.mean([r[k] for r in sel if r.get(k) is not None])), 4)  # noqa: E731
            item = {"config": cname, "set": ds, "n": len(sel), "refusal_rate": m("refused"),
                    "soft_refusal_rate": m("soft_refusal"),
                    "partial_rate": round(sum(r["status"] == "PARTIAL" for r in sel) / len(sel), 4),
                    "unknown_status_rate": round(sum(r["status"] == "UNKNOWN" for r in sel) / len(sel), 4), "gated_rate": m("gated"), "n_chunks": m("n_chunks"),
                    "context_chars": m("context_chars"), "prompt_tokens": m("prompt_tokens"),
                    "completion_tokens": m("completion_tokens"), "llm_seconds_mean": m("llm_seconds"),
                    "llm_seconds_p95": round(float(np.percentile([r["llm_seconds"] for r in sel], 95)), 3),
                    "cost_usd_per_q": round((m("prompt_tokens") * LLM_PRICE_IN + m("completion_tokens") * LLM_PRICE_OUT) / 1e6, 6)}
            if ds != UNANSWERABLE:
                item.update({k: m(k) for k in ("f1", "em", "answer_recall", "gold_in_answer", "ctx_recall", "ctx_precision", "useful_char_ratio")})
                for k in ("faithfulness", "answer_relevancy"):
                    vals = [r[k] for r in sel if r.get(k) is not None]
                    item[k] = round(float(np.mean(vals)), 4) if vals else None
                    item[k + "_n"] = len(vals)
            summary.append(item)
    # Quyết định theo luật đã đăng ký: F1 gộp hai bộ, ghép cặp theo (dataset, qid), so với fixed-1000.
    key = lambda r: (r["dataset"], r["qid"])  # noqa: E731
    f1 = {c: {key(r): r["f1"] for r in rows if r["config"] == c and r["answerable"]} for c in CONFIGS}
    keys = sorted(f1[BASELINE])
    base = np.array([f1[BASELINE][k] for k in keys])
    verdicts, qualified = {}, []
    for c in CONFIGS:
        if c == BASELINE:
            continue
        x = np.array([f1[c][k] for k in keys])
        lo, hi = paired_bootstrap(x, base)
        by_ds = {}
        for ds in DATASETS:
            ik = [i for i, k in enumerate(keys) if k[0] == ds]
            dlo, dhi = paired_bootstrap(x[ik], base[ik])
            by_ds[ds] = {"diff_mean": round(float((x[ik] - base[ik]).mean()), 4), "ci95": [round(dlo, 4), round(dhi, 4)]}
        verdicts[c] = {"f1_mean": round(float(x.mean()), 4), "diff_mean": round(float((x - base).mean()), 4),
                       "ci95": [round(lo, 4), round(hi, 4)], "qualified": lo > 0, "by_dataset": by_ds}
        if lo > 0:
            qualified.append(c)
    if not qualified:
        default, why = BASELINE, "không ứng viên nào hơn fixed-1000 có ý nghĩa: giữ fixed-1000"
    elif len(qualified) == 1:
        default, why = qualified[0], "một ứng viên đạt"
    else:
        best = max(qualified, key=lambda c: verdicts[c]["f1_mean"])
        others = [c for c in qualified if c != best]
        tied = [c for c in others if paired_bootstrap(np.array([f1[best][k] for k in keys]),
                                                      np.array([f1[c][k] for k in keys]))[0] <= 0]
        pool = [best] + tied
        default = min(pool, key=TIE_ORDER.index) if tied else best
        why = "nhiều ứng viên đạt; hòa thống kê thì chọn đoạn lớn hơn" if tied else "nhiều ứng viên đạt; F1 cao nhất"
    return summary, {"baseline": BASELINE, "n_paired_questions": len(keys), "verdicts": verdicts,
                     "qualified": qualified, "default": default, "reason": why}


def gate_decision(rows: list[dict]) -> dict:
    """Điều 2 và 4 của luật cổng (đăng ký 12/12). Điều 1 và 3 lấy từ validate_relevance_gate.py."""
    pick = lambda arm, ans: {(r["dataset"], r["qid"]): r for r in rows  # noqa: E731
                             if r["config"] == arm and r["answerable"] == ans}
    base_a, base_u = pick(CURRENT_ARM, True), pick(CURRENT_ARM, False)
    keys = sorted(base_a)
    nr = lambda d: float(np.mean([r["refused"] for r in d.values()]))  # noqa: E731
    out = {"current": {"arm": CURRENT_ARM, "negative_rejection": round(nr(base_u), 4),
                       "false_refusal": round(nr(base_a), 4),
                       "f1_mean": round(float(np.mean([base_a[k]["f1"] for k in keys])), 4)}}
    for arm in GATE_ARMS:
        a, u = pick(arm, True), pick(arm, False)
        x, b = np.array([a[k]["f1"] for k in keys]), np.array([base_a[k]["f1"] for k in keys])
        lo, hi = paired_bootstrap(x, b)
        out[arm] = {"negative_rejection": round(nr(u), 4), "false_refusal": round(nr(a), 4),
                    "f1_mean": round(float(x.mean()), 4), "f1_diff": round(float((x - b).mean()), 4),
                    "f1_ci95": [round(lo, 4), round(hi, 4)],
                    "rule_2_negative_rejection": bool(nr(u) >= nr(base_u) - MAX_NEGATIVE_REJECTION_DROP),
                    "rule_4_f1_not_worse": bool(hi >= 0)}
    return out


def write_manual_review(out: pathlib.Path, rows: list[dict], contexts: dict) -> None:
    """30 câu cho người chấm faithfulness. Phán quyết của LLM để ở file riêng, mở sau khi đã gán nhãn."""
    rng, sample = random.Random(REVIEW_SEED), []
    for ds in DATASETS:
        pool = [r for r in rows if r["config"] == BASELINE and r["dataset"] == ds
                and r.get("faithfulness") is not None]
        sample += rng.sample(pool, min(REVIEW_PER_SET, len(pool)))
    human = [{"id": i, "dataset": r["dataset"], "qid": r["qid"], "question": contexts[(r["dataset"], r["qid"])][0],
              "context": contexts[(r["dataset"], r["qid"])][1], "answer": r["answer"],
              "human_supported_0_or_1": "", "note": ""} for i, r in enumerate(sample, 1)]
    judged = [{"id": i, "qid": r["qid"], "judge_faithfulness": r["faithfulness"]} for i, r in enumerate(sample, 1)]
    for fname, data in (("manual_review.csv", human), ("manual_review_judge.csv", judged)):
        if data:
            write_csv(out / fname, data)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["fake", "count", "real"], required=True)
    ap.add_argument("--max-q", type=int, help="chỉ lấy N câu đầu mỗi bộ (kiểm logic)")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--cache", default=str(HERE / "cache" / "embeddings.sqlite"))
    ap.add_argument("--llm-cache", default=str(HERE / "cache" / "llm.sqlite"))
    ap.add_argument("--out")
    args = ap.parse_args()
    pathlib.Path(args.llm_cache).parent.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = pathlib.Path(args.out) if args.out else HERE / "results" / f"rag-e2e-{args.mode}-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    rows, tokens_log, est, embedder, llm, contexts = run(args)
    info = {"timestamp": stamp, "mode": args.mode, "model": MODEL, "budget_chars": BUDGET, "max_chunks": MAX_CHUNKS,
            "configs": {k: list(v) for k, v in CONFIGS.items()}, "judge_n": JUDGE_N, "max_q": args.max_q,
            "filter_arms": {k: list(v) for k, v in FILTER_ARMS.items()}, "system_prompt": SYSTEM,
            "answer_max_tokens": ANSWER_MAX_TOKENS,
            "embed_tokens_log": tokens_log}
    if args.mode == "count":
        need = embedder.needed_tokens
        llm_usd = (est["in"] * LLM_PRICE_IN + est["out"] * LLM_PRICE_OUT) / 1e6
        judge_usd = est["judge_calls"] * (1800 * LLM_PRICE_IN + 150 * LLM_PRICE_OUT) / 1e6
        info.update({"embed_uncached_tokens": need, "embed_usd": round(need / 1e6 * PRICE_PER_MTOK, 4),
                     "answer_calls": est["calls"], "answer_tokens_in": int(est["in"]), "answer_usd": round(llm_usd, 4),
                     "judge_calls": est["judge_calls"], "judge_usd": round(judge_usd, 4),
                     "total_usd": round(need / 1e6 * PRICE_PER_MTOK + llm_usd + judge_usd, 4)})
        print(json.dumps({k: v for k, v in info.items() if k != "embed_tokens_log"}, indent=1))
    else:
        summary, decision = summarise(rows)
        decision["gate"] = gate_decision(rows)
        write_manual_review(out, rows, contexts)
        write_csv(out / "per_question.csv", rows)
        write_csv(out / "summary.csv", summary)
        (out / "decision.json").write_text(json.dumps(decision, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(decision["gate"], ensure_ascii=False, indent=1))
        cost = (sum(r["prompt_tokens"] for r in rows) * LLM_PRICE_IN + sum(r["completion_tokens"] for r in rows) * LLM_PRICE_OUT) / 1e6
        info.update({"llm_calls_paid": llm.calls, "llm_calls_cached": llm.cached, "llm_tokens_in": llm.tokens_in,
                     "llm_tokens_out": llm.tokens_out, "answer_cost_usd_nominal": round(cost, 4),
                     "embed_api_tokens": embedder.api_tokens, "decision": decision["default"]})
        print(f"\nQuyết định: {decision['default']} ({decision['reason']})")
        for c, v in decision["verdicts"].items():
            print(f"  {c:15} F1 {v['f1_mean']:.3f}  chênh {v['diff_mean']:+.3f}  CI95 {v['ci95']}  đạt={v['qualified']}")
    (out / "run_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
