"""Bảng phân tích H2 đợt 1 từ per_question.csv đã lưu. 0 USD.

Chạy: python h2_report.py results/rag-h2-stage1-20261224
Xuất vào chính thư mục đó: report.md, compare.csv (mỗi câu một dòng: A1 cạnh A2, A3).
"""
from __future__ import annotations

import csv
import pathlib
import sys

import eval_rag_e2e as e
import rag_stats

SETS = {"qasper": "Qasper", "mlqa": "MLQA tiếng Việt"}
GROUPS = {"D": "D - đủ bằng chứng, A1 từ chối", "X": "X - bổ sung có chủ đích (nhóm A ngoài D)",
          "C": "C - đủ bằng chứng, A1 trả lời trúng", "R": "R - ngẫu nhiên không điều kiện",
          "W": "W - truy hồi trượt", "N": "N - không có đáp án"}
NUMERIC = ("refused", "f1", "em", "answer_recall", "gold_in_answer", "prompt_tokens", "completion_tokens",
           "ctx_recall", "n_chunks", "context_chars")


def load(folder: pathlib.Path) -> dict:
    """(bộ, qid) -> {nhánh: dòng}; nhóm của câu là hợp các nhóm ở mọi nhánh."""
    out: dict = {}
    with (folder / "per_question.csv").open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            for k in NUMERIC:
                r[k] = float(r[k]) if r.get(k) else None
            item = out.setdefault((r["dataset"], r["qid"]), {"groups": set(), "arms": {}})
            item["groups"] |= set(r["groups"])
            item["arms"][r["arm"]] = r
    return out


def pairs(data: dict, ds: str, group: str, arm: str) -> list[tuple]:
    if arm == "A2" and group not in "DCX":    # A2 chỉ đăng ký cho D, C, X; câu trùng nhóm khác không đại diện
        return []
    return [(v["arms"]["A1"], v["arms"][arm]) for (d, _), v in data.items()
            if d == ds and group in v["groups"] and arm in v["arms"] and "A1" in v["arms"]]


def mean(rows: list[dict], key: str):
    values = [r[key] for r in rows if r[key] is not None]
    return sum(values) / len(values) if values else None


def pct(value) -> str:
    return "-" if value is None else f"{value:.1%}".replace(".", ",")


def num(value, digits=3) -> str:
    return "-" if value is None else f"{value:.{digits}f}".replace(".", ",")


def outcome(a: dict, b: dict) -> str:
    """Thay đổi của một câu so với A1."""
    if a["answer_recall"] is None:    # không có đáp án
        return "cải thiện" if b["refused"] > a["refused"] else "xấu đi" if b["refused"] < a["refused"] else "như cũ"
    better = b["gold_in_answer"] > a["gold_in_answer"] or b["answer_recall"] - a["answer_recall"] >= 0.2
    worse = (b["gold_in_answer"] < a["gold_in_answer"] or a["answer_recall"] - b["answer_recall"] >= 0.2
             or b["refused"] > a["refused"])
    return "lẫn lộn" if better and worse else "cải thiện" if better else "xấu đi" if worse else "như cũ"


def metric_line(label: str, rows: list[dict]) -> str:
    return (f"| {label} | {len(rows)} | {pct(mean(rows, 'refused'))} | {pct(mean(rows, 'answer_recall'))} | "
            f"{pct(mean(rows, 'gold_in_answer'))} | {num(mean(rows, 'f1'))} | {pct(mean(rows, 'ctx_recall'))} | "
            f"{num(mean(rows, 'prompt_tokens'), 0)} | {num(mean(rows, 'completion_tokens'), 0)} |")


HEAD = ["| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |",
        "|" + "---|" * 9]


def report(data: dict) -> str:
    lines = ["# H2 đợt 1 - A1, A2, A3 (DEV, gpt-4o-mini)", "",
             "- Sinh bởi `h2_report.py`. Từng bộ riêng. A1 lấy từ cache của TASK-83.",
             "- Từ chối = `INSUFFICIENT_EVIDENCE`. Với câu có đáp án đó là từ chối nhầm, với câu không có đáp án "
             "(nhóm N) là Negative Rejection.",
             "- A2 dùng bằng chứng chuẩn (thông tin đặc quyền), chỉ để chẩn đoán.", ""]
    for ds, title in SETS.items():
        lines += [f"## {title}", ""]
        for g, name in GROUPS.items():
            base = [v["arms"]["A1"] for (d, _), v in data.items() if d == ds and g in v["groups"] and "A1" in v["arms"]]
            if not base:
                continue
            lines += [f"### {name}", ""] + HEAD + [metric_line("A1", base)]
            for arm in ("A2", "A3"):
                got = [b for _, b in pairs(data, ds, g, arm)]
                if got:
                    lines.append(metric_line(arm, got))
            lines.append("")
            for arm in ("A2", "A3"):
                p = pairs(data, ds, g, arm)
                if p:
                    counts = {k: sum(outcome(a, b) == k for a, b in p) for k in
                              ("cải thiện", "xấu đi", "lẫn lộn", "như cũ")}
                    lines.append(f"- {arm} so A1: " + ", ".join(f"{k} {v}" for k, v in counts.items()) + ".")
            lines.append("")

        lines += ["### A3 tách theo việc giữ bằng chứng (mọi câu có đáp án đã chạy A3)", "",
                  "| Trường hợp | n | Từ chối A1 -> A3 | Answer Recall A1 -> A3 | Gold-in-answer A1 -> A3 |",
                  "|" + "---|" * 5]
        cases = {"A1 đủ bằng chứng, top 3 vẫn đủ": lambda a, b: a["ctx_recall"] == 1 and b["ctx_recall"] == 1,
                 "A1 đủ bằng chứng, top 3 làm mất": lambda a, b: a["ctx_recall"] == 1 and b["ctx_recall"] < 1,
                 "A1 vốn đã không đủ": lambda a, b: a["ctx_recall"] is not None and a["ctx_recall"] < 1}
        for label, keep in cases.items():
            p = [(v["arms"]["A1"], v["arms"]["A3"]) for (d, _), v in data.items()
                 if d == ds and "A3" in v["arms"] and v["arms"]["A1"]["ctx_recall"] is not None
                 and keep(v["arms"]["A1"], v["arms"]["A3"])]
            if p:
                a, b = [x for x, _ in p], [y for _, y in p]
                lines.append(f"| {label} | {len(p)} | " + " | ".join(
                    f"{pct(mean(a, k))} -> {pct(mean(b, k))}" for k in ("refused", "answer_recall", "gold_in_answer"))
                    + " |")
        lines += ["", "### Trả lời khi không có căn cứ (nhóm R)", "",
                  "| Nhánh | Câu ngữ cảnh không có bằng chứng | Trong đó vẫn trả lời | Trả lời mà không chứa đáp án |",
                  "|---|---:|---:|---:|"]
        for arm in ("A1", "A3"):
            rows = [v["arms"][arm] for (d, _), v in data.items() if d == ds and "R" in v["groups"] and arm in v["arms"]]
            none = [r for r in rows if r["ctx_recall"] == 0]
            said = [r for r in none if not r["refused"]]
            lines.append(f"| {arm} | {len(none)}/{len(rows)} | {len(said)} | "
                         f"{sum(not r['gold_in_answer'] for r in said)} |")
        lines += ["", "### Kiểm định A3 - A1 trên R và N (họ chỉ có A3 nên Holm = p)", "",
                  "| Nhóm | Chỉ số | n | Chênh | KTC 95% | p |", "|" + "---|" * 6]
        for group, key in (("R", "answer_recall"), ("R", "gold_in_answer"), ("R", "refused"), ("N", "refused")):
            p = pairs(data, ds, group, "A3")
            if p:
                t = rag_stats.paired([b[key] for _, b in p], [a[key] for a, _ in p])
                lines.append(f"| {group} | {key} | {t['n']} | {t['diff']:+.3f} | [{t['ci_low']:+.3f}; "
                             f"{t['ci_high']:+.3f}] | {t['p']:.3f} |")
        lines.append("")

    lines += ["## MLQA - khắc phục từ chối theo nhóm người đọc", "",
              "Phân loại A/B/C do AI thực hiện, biết trước là câu bị từ chối, **chưa được kiểm định độc lập**.", "",
              "| Mẫu | Nhóm đọc | n | A2 hết từ chối | A2 chứa đáp án | A3 hết từ chối | A3 chứa đáp án |",
              "|" + "---|" * 7]
    for sample, label in (("D", "D (đã đăng ký)"), ("X", "X (bổ sung, không gộp vào D)")):
        for group in "ABC":
            items = [v for (d, _), v in data.items() if d == "mlqa" and sample in v["groups"]
                     and v["arms"]["A1"]["reader_group"] == group]
            if not items:
                continue
            cells = []
            for arm in ("A2", "A3"):
                got = [v["arms"][arm] for v in items if arm in v["arms"]]
                if len(got) != len(items):
                    cells += ["không chạy", "không chạy"]
                    continue
                cells += [f"{sum(not r['refused'] for r in got)}/{len(got)}",
                          f"{int(sum(r['gold_in_answer'] for r in got))}/{len(got)}"]
            lines.append(f"| {label} | {group} | {len(items)} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def compare_rows(data: dict) -> list[dict]:
    out = []
    for (ds, qid), v in sorted(data.items()):
        a = v["arms"]["A1"]
        row = {"dataset": ds, "qid": qid, "groups": "".join(sorted(v["groups"])), "reader_group": a["reader_group"],
               "question": a["question"]}
        for arm in ("A1", "A2", "A3"):
            r = v["arms"].get(arm)
            for k in ("answer", "status", "refused", "answer_recall", "gold_in_answer", "f1", "ctx_recall",
                      "prompt_tokens"):
                row[f"{arm}_{k}"] = None if r is None else r[k]
            if arm != "A1":
                row[f"{arm}_outcome"] = None if r is None else outcome(a, r)
        out.append(row)
    return out


def main() -> None:
    folder = pathlib.Path(sys.argv[1])
    data = load(folder)
    (folder / "report.md").write_text(report(data), encoding="utf-8")
    e.write_csv(folder / "compare.csv", compare_rows(data))
    print("->", folder / "report.md")


if __name__ == "__main__":
    main()
