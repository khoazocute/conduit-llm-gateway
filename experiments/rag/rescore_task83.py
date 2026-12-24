"""H1 (21/12): chấm lại TASK-83 từ câu trả lời đã lưu, tách riêng từng bộ. Không gọi API, không sửa file gốc.

Đọc per_question.csv của lần chạy thật và đáp án trong data/prepared-83, thêm Answer Recall và Gold-in-answer,
xuất vào một thư mục mới: per_question.csv, groups.csv, paired.csv, manual_sample.csv, report.md.

Chạy: python rescore_task83.py [--out results/<thư mục mới>]
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import random
import sys

import numpy as np

import eval_rag_e2e as e

SOURCE = e.HERE / "results" / "rag-e2e-real-task83-20261212-230651"
OUT = e.HERE / "results" / "rag-e2e-task83-rescore-20261224"
DATASETS = {"qasper": "Qasper", "mlqa": "MLQA tiếng Việt"}
SAMPLE_CONFIG, SEED = "structure-500", 42

# Nhóm con của câu có đáp án: (tên, điều kiện). "Đủ bằng chứng" = Context Recall 1, tức mọi đoạn bằng chứng được
# phủ >= 50% ký tự (budget_recall), không đảm bảo trọn câu chữ.
GROUPS = {
    "all": lambda r: True,
    "answered": lambda r: not r["refused"],
    "refused": lambda r: r["refused"],
    "full_evidence": lambda r: r["ctx_recall"] == 1,
    "full_evidence_answered": lambda r: r["ctx_recall"] == 1 and not r["refused"],
    "full_evidence_refused": lambda r: r["ctx_recall"] == 1 and r["refused"],
    "partial_evidence": lambda r: 0 < r["ctx_recall"] < 1,
    "no_evidence": lambda r: r["ctx_recall"] == 0,
}


def number(value: str):
    return float(value) if value not in ("", None) else None


def read_rows(path: pathlib.Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["answerable"] = r["answerable"] == "True"
        r["refused"] = r["refused"] == "True"
        for k in ("f1", "em", "ctx_recall", "ctx_precision", "faithfulness", "answer_relevancy",
                  "prompt_tokens", "completion_tokens", "llm_seconds"):
            r[k] = number(r.get(k, ""))
    return rows


def score(rows: list[dict], golds: dict[tuple[str, str], list[str]]) -> None:
    """Thêm answer_recall, gold_in_answer. F1/EM được tính lại để chắc đáp án đang đọc đúng là bản đã chấm."""
    for r in rows:
        if not r["answerable"]:
            continue
        answers = golds[r["dataset"], r["qid"]]
        f1, em = e.f1_em(r["answer"], answers)
        if abs(f1 - r["f1"]) > 5e-4 or em != r["em"]:
            raise ValueError(f"F1/EM tính lại khác file gốc: {r['dataset']} {r['config']} {r['qid']}")
        r["answer_recall"] = e.answer_recall(r["answer"], answers)
        r["gold_in_answer"] = e.gold_in_answer(r["answer"], answers)
        lengths = [n for n in (len(e.normalize_answer(a).split()) for a in answers) if n]
        r["gold_tokens_min"] = min(lengths, default=0)
        r["answer_tokens"] = len(e.normalize_answer(r["answer"]).split())


def mean(rows: list[dict], key: str):
    values = [r[key] for r in rows if r.get(key) is not None]
    return round(float(np.mean(values)), 4) if values else None


def count(rows: list[dict], key: str) -> int:
    return sum(r.get(key) is not None for r in rows)


def group_table(rows: list[dict]) -> list[dict]:
    out = []
    for ds in DATASETS:
        for config in e.CONFIGS.keys() | e.FILTER_ARMS.keys():
            mine = [r for r in rows if r["dataset"] == ds and r["config"] == config and r["answerable"]]
            for name, keep in GROUPS.items():
                sel = [r for r in mine if keep(r)]
                item = {"dataset": ds, "config": config, "group": name, "n": len(sel), "n_dataset": len(mine)}
                for k in ("f1", "em", "answer_recall", "gold_in_answer", "ctx_recall", "ctx_precision",
                          "faithfulness", "answer_relevancy"):
                    item[k] = mean(sel, k)
                item["faithfulness_n"] = count(sel, "faithfulness")
                item["answer_relevancy_n"] = count(sel, "answer_relevancy")
                item["refusal_rate"] = mean(sel, "refused")
                item["partial_status_n"] = sum(r["status"] == "PARTIAL" for r in sel)
                out.append(item)
    order = list(e.CONFIGS) + list(e.FILTER_ARMS)
    return sorted(out, key=lambda x: (x["dataset"], order.index(x["config"]), list(GROUPS).index(x["group"])))


def paired_table(rows: list[dict]) -> list[dict]:
    """Chênh so với fixed-1000 trên từng bộ. Thăm dò sau khi đã thấy dữ liệu: không hiệu chỉnh, không quyết định."""
    out = []
    for ds in DATASETS:
        by = {c: {r["qid"]: r for r in rows if r["dataset"] == ds and r["config"] == c and r["answerable"]}
              for c in e.CONFIGS}
        qids = sorted(by[e.BASELINE])
        for config in e.CONFIGS:
            if config == e.BASELINE:
                continue
            for k in ("f1", "answer_recall", "gold_in_answer"):
                a = np.array([by[config][q][k] for q in qids], float)
                b = np.array([by[e.BASELINE][q][k] for q in qids], float)
                lo, hi = e.paired_bootstrap(a, b)
                out.append({"dataset": ds, "config": config, "metric": k, "n": len(qids),
                            "diff_vs_fixed_1000": round(float((a - b).mean()), 4),
                            "ci95_low": round(lo, 4), "ci95_high": round(hi, 4)})
    return out


def manual_sample(rows: list[dict], questions: dict) -> list[dict]:
    """10 câu (5 mỗi bộ) lấy phân tầng theo chỗ chỉ số mới dễ sai: trúng mà F1 thấp, gần trúng, trượt, từ chối."""
    strata = [
        ("gold_in_f1_low", 2, lambda r: not r["refused"] and r["gold_in_answer"] and r["f1"] < 0.3),
        ("recall_high_not_contiguous", 1, lambda r: not r["refused"] and r["answer_recall"] >= 0.5 and not r["gold_in_answer"]),
        ("answered_recall_zero", 1, lambda r: not r["refused"] and r["answer_recall"] == 0),
        ("refused", 1, lambda r: r["refused"]),
    ]
    rng, out = random.Random(SEED), []
    for ds in DATASETS:
        pool = sorted((r for r in rows if r["dataset"] == ds and r["config"] == SAMPLE_CONFIG and r["answerable"]),
                      key=lambda r: r["qid"])
        for name, k, keep in strata:
            for r in rng.sample([r for r in pool if keep(r)], k):
                q = questions[ds, r["qid"]]
                out.append({"dataset": ds, "qid": r["qid"], "stratum": name, "question": q["question"],
                            "golds": " | ".join(q["answers"]), "answer": r["answer"], "status": r["status"],
                            "f1": r["f1"], "answer_recall": round(r["answer_recall"], 4),
                            "gold_in_answer": r["gold_in_answer"], "ctx_recall": r["ctx_recall"]})
    return out


def fmt(value, pct: bool = False) -> str:
    if value is None:
        return "-"
    return f"{value * 100:.1f}%".replace(".", ",") if pct else f"{value:.3f}".replace(".", ",")


def report(rows: list[dict], groups: list[dict], paired: list[dict]) -> str:
    order = list(e.CONFIGS) + list(e.FILTER_ARMS)
    g = {(x["dataset"], x["config"], x["group"]): x for x in groups}
    lines = ["# TASK-83 chấm lại theo từng bộ (dữ liệu DEV)", "",
             "- Sinh bởi `rescore_task83.py` từ câu trả lời đã lưu, chi phí API 0 USD. Không phải lần chạy mới.",
             "- Pool 10 tài liệu mỗi câu, gpt-4o-mini, nhánh cổng chỉ chạy trên fixed-1000. Không dùng làm bảng test.",
             "- F1, Exact Match, Answer Recall, Gold-in-answer tính trên toàn bộ câu có đáp án, kể cả từ chối.",
             "- p95 là thời gian của riêng lời gọi LLM (4 luồng), không phải đầu-cuối. USD/câu không gồm chấm điểm.", ""]
    for ds, title in DATASETS.items():
        lines += [f"## {title}", "",
                  "| Cấu hình | Context Recall | Context Precision | F1 | EM | Answer Recall | Gold-in-answer | "
                  "Faithfulness (n) | Answer Relevancy (n) | False Refusal | Negative Rejection | p95 LLM (s) | USD/câu |",
                  "|" + "---|" * 13]
        for c in order:
            a = g[ds, c, "all"]
            mine = [r for r in rows if r["dataset"] == ds and r["config"] == c and r["answerable"]]
            neg = [r for r in rows if r["dataset"] == e.UNANSWERABLE and r["config"] == c]
            usd = (mean(mine, "prompt_tokens") * e.LLM_PRICE_IN
                   + mean(mine, "completion_tokens") * e.LLM_PRICE_OUT) / 1e6
            p95 = float(np.percentile([r["llm_seconds"] for r in mine], 95))
            nr = f"{fmt(mean(neg, 'refused'), True)} (n={len(neg)})" if ds == "qasper" else "chưa đo"
            faith = f"{fmt(a['faithfulness'])} ({a['faithfulness_n']})" if a["faithfulness_n"] else "chưa đo"
            relev = f"{fmt(a['answer_relevancy'])} ({a['answer_relevancy_n']})" if a["answer_relevancy_n"] else "chưa đo"
            lines.append(f"| {c} | {fmt(a['ctx_recall'], True)} | {fmt(a['ctx_precision'], True)} | {fmt(a['f1'])} | "
                         f"{fmt(a['em'], True)} | {fmt(a['answer_recall'], True)} | {fmt(a['gold_in_answer'], True)} | "
                         f"{faith} | {relev} | {fmt(a['refusal_rate'], True)} | {nr} | {p95:.2f} | {usd:.6f} |")
        lines += ["", "### Theo nhóm", "",
                  "| Cấu hình | Nhóm | n / mẫu số | F1 | EM | Answer Recall | Gold-in-answer |", "|" + "---|" * 7]
        for c in order:
            for name in GROUPS:
                x = g[ds, c, name]
                lines.append(f"| {c} | {name} | {x['n']}/{x['n_dataset']} | {fmt(x['f1'])} | {fmt(x['em'], True)} | "
                             f"{fmt(x['answer_recall'], True)} | {fmt(x['gold_in_answer'], True)} |")
        refused = [r for r in rows if r["dataset"] == ds and r["config"] == SAMPLE_CONFIG and r["answerable"]
                   and r["refused"]]
        short = [r for r in rows if r["dataset"] == ds and r["config"] == SAMPLE_CONFIG and r["answerable"]
                 and r["gold_in_answer"] and r["gold_tokens_min"] <= 1]
        answers = [r for r in rows if r["dataset"] == ds and r["config"] == SAMPLE_CONFIG and r["answerable"]
                   and not r["refused"]]
        lines += ["", f"### Giới hạn của chỉ số mới ({SAMPLE_CONFIG})", "",
                  f"- {sum(r['answer_recall'] > 0 for r in refused)}/{len(refused)} câu từ chối vẫn có Answer Recall > 0, "
                  f"{sum(r['gold_in_answer'] for r in refused)} câu vẫn đạt Gold-in-answer.",
                  f"- {len(short)} câu đạt Gold-in-answer với một đáp án chỉ 1 token (dễ trúng tình cờ).",
                  f"- Độ dài trung vị của câu trả lời không từ chối: {int(np.median([r['answer_tokens'] for r in answers]))} "
                  "token.", ""]
    lines += ["## Chênh so với fixed-1000 (thăm dò, không hiệu chỉnh Holm)", "",
              "| Bộ | Cấu hình | Chỉ số | n | Chênh | KTC 95% |", "|" + "---|" * 6]
    for x in paired:
        lines.append(f"| {x['dataset']} | {x['config']} | {x['metric']} | {x['n']} | {x['diff_vs_fixed_1000']:+.4f} | "
                     f"[{x['ci95_low']:+.4f}; {x['ci95_high']:+.4f}] |")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(OUT))
    out = pathlib.Path(ap.parse_args().out).resolve()
    if out == SOURCE.resolve():
        sys.exit("Không ghi vào thư mục kết quả gốc")
    questions = {(ds, q["qid"]): q for ds in DATASETS for q in e.load(ds)[1]}
    rows = read_rows(SOURCE / "per_question.csv")
    score(rows, {k: q["answers"] for k, q in questions.items()})
    groups, paired = group_table(rows), paired_table(rows)
    out.mkdir(parents=True, exist_ok=True)
    fields = ["dataset", "config", "qid", "answerable", "status", "refused", "f1", "em", "answer_recall",
              "gold_in_answer", "gold_tokens_min", "answer_tokens", "ctx_recall", "ctx_precision", "answer"]
    with (out / "per_question.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    e.write_csv(out / "groups.csv", groups)
    e.write_csv(out / "paired.csv", paired)
    e.write_csv(out / "manual_sample.csv", manual_sample(rows, questions))
    (out / "report.md").write_text(report(rows, groups, paired), encoding="utf-8")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
