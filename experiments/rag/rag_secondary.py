"""Phân tích PHỤ cho H3 (bổ sung 24/12, sau H2). Không thay metric đã đăng ký, không tham gia chọn cấu hình.

Tất cả đều là phép đo tự động đơn giản, KHÔNG kết luận hallucination:
- content_refused: câu ĐẦU của câu trả lời nói tài liệu không có/không nêu (heuristic theo mẫu chữ).
- retrieval_failure: không đoạn nào phủ bằng chứng chuẩn (vẫn có thể có bằng chứng tương đương ở đoạn khác).
- generation_failure: đủ bằng chứng chuẩn mà vẫn từ chối (theo STATUS hoặc theo nội dung).
- suspected_unsupported_answer: có trả lời nhưng không có bằng chứng chuẩn hoặc câu vốn không có đáp án; CẦN người
  hoặc Faithfulness kiểm, không phải kết luận bịa.
"""
from __future__ import annotations

import re
import unicodedata

import eval_rag_e2e as e

_CONTRAST = re.compile(r"(?i)\b(nhưng|tuy nhiên|tuy vậy|song|however|but|although)\b")
_NEGATED = re.compile(
    r"(?i)((tài liệu|đoạn trích|các đoạn|ngữ cảnh)[^,;]{0,60}?\b(không|chưa)\b|không có thông tin|không được (đề cập|nêu)|"
    r"\b(excerpts?|documents?|context|text|passages?)\b[^,;]{0,40}?\b(do|does) not\b|"
    r"\bnot (explicitly )?(mentioned|specified|provided|stated|listed|described)\b|\bno (specific )?information\b)")


def content_refused(answer: str) -> bool:
    text = unicodedata.normalize("NFC", answer or "").strip()
    if not text or e.is_refusal(text):
        return True
    first = re.split(r"(?<=[.!?])\s+", text)[0]
    return bool(_NEGATED.search(_CONTRAST.split(first)[0]))


def retrieval_metrics(question: dict, pre_spans: list, post_spans: list) -> dict:
    """Spans: (doc_id, đầu, cuối, độ dài) theo thứ hạng; None nếu không định vị được."""
    doc = question.get("doc_id")
    if not doc or any(s is None for s in pre_spans + post_spans):
        return {}
    out = {"gold_document_hit_at_1": int(any(s[0] == doc for s in pre_spans[:1])),
           "gold_document_hit_at_5": int(any(s[0] == doc for s in pre_spans[:5]))}
    if post_spans:
        out["gold_doc_share"] = round(sum(s[0] == doc for s in post_spans) / len(post_spans), 4)
    if question.get("evidence"):
        out["evidence_rank"] = next((rank for rank, s in enumerate(pre_spans, 1) if s[0] == doc and any(
            min(s[2], ev["end"]) > max(s[1], ev["start"]) for ev in question["evidence"])), None)
    return out


def answer_metrics(answerable: bool, status_refused: int, answer: str, ctx_recall: float | None) -> dict:
    said_no = content_refused(answer)
    out = {"status_refused": status_refused, "content_refused": int(said_no),
           "status_content_mismatch": int(bool(status_refused) != said_no)}
    refused_any = bool(status_refused) or said_no
    if answerable and ctx_recall is not None:
        out["retrieval_failure"] = int(ctx_recall == 0)
        out["generation_failure"] = int(ctx_recall == 1 and refused_any)
        out["suspected_unsupported_answer"] = int(not said_no and ctx_recall == 0)
    elif not answerable:
        out["suspected_unsupported_answer"] = int(not said_no)
    return out


RATES = ("status_refused", "content_refused", "status_content_mismatch", "gold_document_hit_at_1",
         "gold_document_hit_at_5", "gold_doc_share", "retrieval_failure", "generation_failure",
         "suspected_unsupported_answer")


def summarise(rows: list[dict]) -> list[dict]:
    """Một dòng mỗi (bộ, cấu hình, có/không đáp án). Lỗi kỹ thuật bị loại."""
    out = []
    keys = dict.fromkeys((r["dataset"], r["config"], r["answerable"]) for r in rows if not r["error"])
    for ds, code, answerable in keys:
        sel = [r for r in rows if (r["dataset"], r["config"], r["answerable"]) == (ds, code, answerable)
               and not r["error"]]
        item = {"dataset": ds, "config": code, "answerable": int(answerable), "n": len(sel)}
        for key in RATES:
            values = [r[key] for r in sel if r.get(key) is not None]
            item[key] = round(sum(values) / len(values), 4) if values else None
            item[key + "_n"] = len(values)
        ranks = sorted(r["evidence_rank"] for r in sel if r.get("evidence_rank"))
        item["evidence_found"] = len(ranks)
        item["evidence_rank_median"] = ranks[len(ranks) // 2] if ranks else None
        item["sources_unverified"] = sum(r.get("sources_match") is None for r in sel)
        out.append(item)
    return out


def markdown(items: list[dict]) -> str:
    cols = [("STATUS từ chối", "status_refused"), ("Nội dung từ chối", "content_refused"),
            ("Lệch STATUS/nội dung", "status_content_mismatch"), ("Đúng bài @1", "gold_document_hit_at_1"),
            ("Đúng bài @5", "gold_document_hit_at_5"), ("Thiếu bằng chứng chuẩn", "retrieval_failure"),
            ("Đủ bằng chứng mà từ chối", "generation_failure"), ("Nghi không căn cứ", "suspected_unsupported_answer")]
    lines = ["## Phân tích phụ (heuristic, không dùng để chọn cấu hình, không kết luận bịa)", "",
             "| Bộ | Cấu hình | Có đáp án | n | " + " | ".join(c[0] for c in cols) + " | Thứ hạng bằng chứng (trung vị) |",
             "|" + "---|" * (len(cols) + 5)]
    for i in items:
        cells = ["-" if i[k] is None else f"{i[k]:.1%}" for _, k in cols]
        lines.append(f"| {i['dataset']} | {i['config']} | {'có' if i['answerable'] else 'không'} | {i['n']} | "
                     + " | ".join(cells) + f" | {i['evidence_rank_median'] or '-'} |")
    return "\n".join(lines) + "\n"
