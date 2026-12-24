"""Tổng hợp H2 A1-A5 từ per_question.csv và tests.csv của lượt `--stage all --mode offline`. 0 USD.

Chạy: python h2_report_all.py results/rag-h2-all-20261224
Xuất: report_all.md, compare_all.csv. "Đúng" ở đây nghĩa là Gold-in-answer (so chuỗi), KHÔNG phải Answer
Correctness. Chuẩn hóa số chỉ là phân tích bổ sung, không đổi metric đã đăng ký.
"""
from __future__ import annotations

import csv
import pathlib
import re
import sys

import eval_rag_e2e as e
import h2_report as r
from h2_experiment import NOTES, h, read_cache

ARMS = ["A1", "A2", "A3", "A4", "A5"]
WORDS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}
WORDS |= {"một": "1", "hai": "2", "ba": "3", "bốn": "4", "sáu": "6", "bảy": "7", "tám": "8", "chín": "9", "mười": "10"}
VI = re.compile(r"[ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ]", re.I)


def normalise_numbers(text: str) -> str:
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.lower())
    return re.sub(r"\w+", lambda m: WORDS.get(m.group(), m.group()), text)


def golds_by_key() -> dict:
    out = {}
    with h.closing(read_cache()) as db:
        for name, q, _, _ in h.rank_pools(db):
            out["qasper" if name == e.UNANSWERABLE else name, q["qid"]] = q.get("answers") or []
    return out


def change(a: dict, b: dict) -> str:
    """Phân loại một câu có đáp án so với A1."""
    if a["refused"] and not b["refused"]:
        return "hết từ chối, đúng" if b["gold_in_answer"] else "hết từ chối, sai theo chuỗi"
    if not a["refused"] and b["refused"]:
        return "đúng -> từ chối" if a["gold_in_answer"] else "trả lời sai -> từ chối"
    if a["gold_in_answer"] and not b["gold_in_answer"]:
        return "đúng -> trả lời sai"
    if not a["gold_in_answer"] and b["gold_in_answer"] and not b["refused"]:
        return "sai -> đúng"
    return "như cũ"


KINDS = ["hết từ chối, đúng", "hết từ chối, sai theo chuỗi", "sai -> đúng", "đúng -> trả lời sai", "đúng -> từ chối",
         "trả lời sai -> từ chối"]


def keep_rules(data: dict, tests: list[dict], arm: str) -> list[str]:
    out = []
    for ds in r.SETS:
        t = next(t for t in tests if (t["dataset"], t["arm"], t["group"], t["metric"]) == (ds, arm, "R", "answer_recall"))
        diff, p = float(t["diff"]), float(t["p_holm"])
        c = r.pairs(data, ds, "C", arm)
        lost = sum((b["refused"] > a["refused"]) or b["gold_in_answer"] < a["gold_in_answer"] for a, b in c)
        line = f"| {arm} | {r.SETS[ds]} | {diff:+.3f} (p Holm {p:.3f}): {'đạt' if diff > 0 and p < 0.05 else 'trượt'} | "
        n = r.pairs(data, ds, "N", arm)
        if n:
            drop = sum(a["refused"] for a, _ in n) - sum(b["refused"] for _, b in n)
            line += f"giảm {int(drop)}/{len(n)}: {'đạt' if drop <= 2 else 'trượt'} | "
        else:
            line += "không có nhóm N | "
        out.append(line + f"{lost}/{len(c)}: {'đạt' if lost <= 1 else 'trượt'} |")
    return out


def main() -> None:
    folder = pathlib.Path(sys.argv[1])
    data = r.load(folder)
    with (folder / "tests.csv").open(encoding="utf-8", newline="") as fh:
        tests = list(csv.DictReader(fh))
    golds = golds_by_key()
    with NOTES.open(encoding="utf-8", newline="") as fh:
        reader = {x["qid"]: x["reader_group"][0] for x in csv.DictReader(fh)}
    for (ds, qid), v in data.items():
        for row in v["arms"].values():
            g = golds[ds, qid]
            row["num_gold_in"] = float(e.gold_in_answer(normalise_numbers(row["answer"]),
                                                        [normalise_numbers(x) for x in g])) if g else None

    lines = ["# H2 - tổng hợp A1-A5 (DEV, gpt-4o-mini)", "",
             "Sinh bởi `h2_report_all.py`. Từng bộ riêng. Nhóm R quyết định. \"Đúng\" = Gold-in-answer (so chuỗi), "
             "không phải Answer Correctness. A2 dùng bằng chứng chuẩn, chỉ chẩn đoán.", ""]
    for ds, title in r.SETS.items():
        lines += [f"## {title}", ""]
        for g, name in r.GROUPS.items():
            base = [v["arms"]["A1"] for (d, _), v in data.items() if d == ds and g in v["groups"]]
            if not base:
                continue
            lines += [f"### {name}", ""] + r.HEAD + [r.metric_line("A1", base)]
            for arm in ARMS[1:]:
                got = [b for _, b in r.pairs(data, ds, g, arm)]
                if got:
                    lines.append(r.metric_line(arm, got))
            lines.append("")

        lines += ["### Kiểm định so A1 (Holm trong A3, A4, A5 theo từng nhóm và chỉ số)", "",
                  "| Nhóm | Chỉ số | Nhánh | n | Chênh | KTC 95% | p | p Holm |", "|" + "---|" * 8]
        for t in tests:
            if t["dataset"] == ds:
                lines.append(f"| {t['group']} | {t['metric']} | {t['arm']} | {t['n']} | {float(t['diff']):+.3f} | "
                             f"[{float(t['ci_low']):+.3f}; {float(t['ci_high']):+.3f}] | {float(t['p']):.3f} | "
                             f"{float(t['p_holm']):.3f} |")
        answerable = [v for (d, _), v in data.items() if d == ds and v["arms"]["A1"]["answer_recall"] is not None]
        for label, keep in (("Chỉ nhóm R (quyết định)", lambda v: "R" in v["groups"]),
                            ("Mọi câu có đáp án đã chạy (mẫu trộn, không đại diện)", lambda v: True)):
            lines += ["", f"### Thay đổi từng câu so A1 - {label}", "",
                      "| Nhánh | n | " + " | ".join(KINDS) + " |", "|" + "---|" * (len(KINDS) + 2)]
            for arm in ("A3", "A4", "A5"):
                got = [change(v["arms"]["A1"], v["arms"][arm]) for v in answerable if arm in v["arms"] and keep(v)]
                lines.append(f"| {arm} | {len(got)} | " + " | ".join(str(got.count(k)) for k in KINDS) + " |")
        lines += ["", "### Trả lời khi không có căn cứ (R: ngữ cảnh không có bằng chứng chuẩn; N: không có đáp án)", "",
                  "| Nhánh | R không bằng chứng | Trong đó trả lời | Trả lời, không chứa đáp án | N trả lời |",
                  "|" + "---|" * 5]
        for arm in ("A1", "A3", "A4", "A5"):
            got = [v["arms"][arm] for (d, _), v in data.items() if d == ds and "R" in v["groups"] and arm in v["arms"]]
            none = [x for x in got if x["ctx_recall"] == 0]
            said = [x for x in none if not x["refused"]]
            n = [v["arms"][arm] for (d, _), v in data.items() if d == ds and "N" in v["groups"] and arm in v["arms"]]
            lines.append(f"| {arm} | {len(none)}/{len(got)} | {len(said)} | "
                         f"{sum(not x['gold_in_answer'] for x in said)} | "
                         f"{f'{sum(not x['refused'] for x in n)}/{len(n)}' if n else '-'} |")
        lines += ["", "### Phân tích bổ sung trên nhóm R: chuẩn hóa số, ngôn ngữ câu trả lời", "",
                  "| Nhánh | Gold-in-answer | Gold-in-answer sau chuẩn hóa số | Câu trả lời (không từ chối) có chữ tiếng Việt |",
                  "|" + "---|" * 4]
        for arm in ("A1", "A3", "A4", "A5"):
            got = [v["arms"][arm] for (d, _), v in data.items()
                   if d == ds and "R" in v["groups"] and arm in v["arms"] and v["arms"][arm]["num_gold_in"] is not None]
            said = [x for x in got if not x["refused"]]
            lines.append(f"| {arm} | {r.pct(r.mean(got, 'gold_in_answer'))} | {r.pct(r.mean(got, 'num_gold_in'))} | "
                         f"{sum(bool(VI.search(x['answer'])) for x in said)}/{len(said)} |")
        lines.append("")

    lines += ["## Luật giữ (đăng ký trước)", "",
              "| Nhánh | Bộ | 1. Answer Recall trên R | 2. Từ chối trên N | 3. Câu C bị mất |", "|" + "---|" * 5]
    for arm in ("A3", "A4", "A5"):
        lines += keep_rules(data, tests, arm)
    lines += ["", "Luật 4 (injection) chưa chạy, cần duyệt chi phí riêng.", "",
              "## MLQA - theo nhóm người đọc (nhãn AI, chưa kiểm định)", "",
              "Câu A1 từ chối dù đủ bằng chứng. Mỗi ô: trả lời / trả lời và chứa đáp án.", "",
              "| Mẫu | Nhóm đọc | n | " + " | ".join(ARMS[1:]) + " |", "|" + "---|" * 7]
    for sample in "DX":
        for group in "ABC":
            items = [v for (d, q), v in data.items() if d == "mlqa" and sample in v["groups"] and reader.get(q) == group]
            if not items:
                continue
            cells = []
            for arm in ARMS[1:]:
                got = [v["arms"][arm] for v in items if arm in v["arms"]]
                cells.append(f"{sum(not x['refused'] for x in got)} / "
                             f"{int(sum(x['gold_in_answer'] for x in got if not x['refused']))}"
                             if len(got) == len(items) else "không chạy")
            lines.append(f"| {sample} | {group} | {len(items)} | " + " | ".join(cells) + " |")
    (folder / "report_all.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    out = []
    for (ds, qid), v in sorted(data.items()):
        a = v["arms"]["A1"]
        row = {"dataset": ds, "qid": qid, "groups": "".join(sorted(v["groups"])), "question": a["question"],
               "gold": " | ".join(golds[ds, qid])}
        for arm in ARMS:
            x = v["arms"].get(arm)
            for k in ("answer", "refused", "answer_recall", "gold_in_answer", "num_gold_in", "f1", "ctx_recall"):
                row[f"{arm}_{k}"] = None if x is None else x[k]
            if arm in ("A3", "A4", "A5"):
                row[f"{arm}_change"] = None if x is None or a["answer_recall"] is None else change(a, x)
        out.append(row)
    e.write_csv(folder / "compare_all.csv", out)
    print("->", folder / "report_all.md")


if __name__ == "__main__":
    main()
