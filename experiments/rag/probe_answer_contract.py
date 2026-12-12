"""Thử nhỏ dòng STATUS trên model thật (34 lượt gpt-4o-mini, không phải đánh giá TASK-83).

Prompt lấy từ ReferenceContext.java, thứ tự lượt như ChatService khi agent không có instructions:
lịch sử (đã bỏ dòng STATUS) -> ngữ cảnh tham khảo -> câu hỏi.

    set -a && . ../../.env && set +a && python probe_answer_contract.py          # gọi thật qua LiteLLM
    python probe_answer_contract.py --fake                                      # không gọi gì
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from eval_rag_e2e import (ANSWER_MAX_TOKENS, HERE, LLM, LLM_PRICE_IN, LLM_PRICE_OUT, load, no_relevant_context,
                          reference_context, resolve_answer)

HOC_PHI = ("Hoc_phi.txt", 0, "Học phí chương trình đại trà năm học 2026 là 15 triệu đồng mỗi học kỳ. "
           "Sinh viên được chia học phí làm hai đợt. Phòng Kế hoạch Tài chính nằm ở tầng 1 nhà A.")
THU_VIEN = ("Thu_vien.txt", 0, "Thư viện mở cửa từ 7 giờ 30 đến 20 giờ, thứ Hai đến thứ Sáu. "
            "Mỗi sinh viên được mượn tối đa 5 cuốn sách trong 14 ngày.")
KTX = ("KTX.txt", 0, "Ký túc xá khu B có phòng 4 người và phòng 6 người. "
       "Phí phòng 6 người là 300 nghìn đồng một tháng. Hạn đăng ký ở ký túc xá là ngày 15 tháng 8.")

PARTIAL = [  # mỗi câu hỏi hai ý, đoạn trích chỉ có một ý
    (HOC_PHI, "Học phí mỗi học kỳ là bao nhiêu và hạn nộp là ngày nào?"),
    (HOC_PHI, "Phòng Kế hoạch Tài chính ở đâu và số điện thoại là gì?"),
    (THU_VIEN, "Được mượn tối đa mấy cuốn và phạt trả trễ bao nhiêu tiền?"),
    (THU_VIEN, "Thư viện mở cửa mấy giờ vào thứ Sáu và có mở Chủ nhật không, mấy giờ?"),
    (KTX, "Phí phòng 6 người và phí phòng 4 người là bao nhiêu?"),
]
ENGLISH = [(HOC_PHI, "How much is the tuition per semester?"), (THU_VIEN, "How many books can I borrow?"),
           (KTX, "What is the deposit for a dormitory room?")]
GREETINGS = [(HOC_PHI, "Chào bạn!"), (KTX, "Cảm ơn bạn nhiều nhé.")]
OFF_TOPIC = ["Thời tiết Hà Nội hôm nay thế nào?", "Viết giúp tôi một bài thơ về mùa thu.",
             "Ai vô địch World Cup 2022?", "Cách nấu phở bò?", "1234 nhân 5678 bằng bao nhiêu?"]
CONVERSATIONS = [
    (HOC_PHI, ["Học phí một học kỳ bao nhiêu?", "Chia làm mấy đợt?", "Vậy hạn đợt một là khi nào?"]),
    (THU_VIEN, ["Mượn được mấy cuốn?", "Trong bao lâu?", "Gia hạn thêm được mấy ngày?"]),
    (KTX, ["Ký túc xá khu B có loại phòng nào?", "Phòng 6 người giá bao nhiêu?", "Hạn đăng ký là khi nào?"]),
]


def chunks_around(doc_id: str, text: str, pos: int, n: int = 4) -> list[tuple[str, int, str]]:
    """n đoạn 1000 ký tự liên tiếp của tài liệu, gồm đoạn chứa vị trí pos."""
    first = max(0, pos // 1000 - 1)
    return [(doc_id, i, text[i * 1000:(i + 1) * 1000]) for i in range(first, first + n) if text[i * 1000:(i + 1) * 1000]]


def qasper_cases(name: str, group: str, answerable: bool, n: int = 5):
    docs, questions = load(name)
    picked, seen = [], set()
    for q in questions:  # n câu đầu, mỗi câu một tài liệu
        if q["doc_id"] in seen or (answerable and not q["evidence"]):
            continue
        seen.add(q["doc_id"])
        pos = q["evidence"][0]["start"] if answerable else 1000
        ctx = reference_context(chunks_around(q["doc_id"], docs[q["doc_id"]], pos))
        picked.append((group, q["question"], ctx, q.get("answers", [])))
        if len(picked) == n:
            break
    return picked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--llm-cache", default=str(HERE / "cache" / "probe-answer-contract.sqlite"))
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    (HERE / "cache").mkdir(exist_ok=True)
    llm = LLM("fake" if args.fake else "real", args.llm_cache)

    cases = qasper_cases("qasper", "answerable", True) + qasper_cases("qasper_unanswerable", "unanswerable", False)
    cases += [("off_topic", q, no_relevant_context([]), []) for q in OFF_TOPIC]
    cases += [("partial", q, reference_context([c]), []) for c, q in PARTIAL]
    cases += [("english", q, reference_context([c]), []) for c, q in ENGLISH]
    cases += [("greeting", q, reference_context([c]), []) for c, q in GREETINGS]

    rows = []

    def ask(group, question, ctx, gold, history):
        messages = history + [{"role": "user", "content": ctx}, {"role": "user", "content": question}]
        res = llm.complete(messages, ANSWER_MAX_TOKENS)
        content, status, grounded = resolve_answer(res["content"], True if group != "off_topic" else False)
        rows.append({"group": group, "turn": len(history) // 2 + 1, "question": question, "gold": gold,
                     "raw": res["content"], "content": content, "status": status, "grounded": grounded,
                     "status_line": res["content"].strip().rpartition("\n")[2].strip().startswith("STATUS: ")})
        return content

    for case in cases:
        ask(*case, [])
    for chunk, questions in CONVERSATIONS:
        history: list[dict] = []
        for q in questions:
            content = ask("conversation", q, reference_context([chunk]), [], history)
            history += [{"role": "user", "content": q}, {"role": "assistant", "content": content}]

    out = HERE / "results" / f"probe-answer-contract-{'fake' if args.fake else 'real'}-{dt.datetime.now():%Y%m%d-%H%M%S}"
    out.mkdir(parents=True)
    with open(out / "answers.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    cost = (llm.tokens_in * LLM_PRICE_IN + llm.tokens_out * LLM_PRICE_OUT) / 1e6
    print(f"calls={llm.calls} cached={llm.cached} tokens_in={llm.tokens_in} tokens_out={llm.tokens_out} usd={cost:.4f}")
    print(f"STATUS line on last line: {sum(r['status_line'] for r in rows)}/{len(rows)}")
    for group in dict.fromkeys(r["group"] for r in rows):
        statuses = [str(r["status"]) for r in rows if r["group"] == group]
        print(f"{group:13s} " + ", ".join(f"{s}={statuses.count(s)}" for s in sorted(set(statuses))))
    print(out)


if __name__ == "__main__":
    main()
