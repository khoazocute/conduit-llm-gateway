"""TASK-76b: cỡ đoạn và cách cắt, đo theo lượng ngữ cảnh. Theo BẢN ĐĂNG KÝ TRƯỚC docs/tasks/2026-11-16/dang-ky-76b.md
(Hùng soạn, commit 8c16f21) và 4 điểm làm rõ Hùng chốt 05/12 (log-khoa.md, mục "TASK-76b: bản đăng ký").

Script riêng, KHÔNG sửa eval_chunking.py (TASK-76, TASK-81 và check_index_combo.py đang dùng); chỉ dùng lại phần
embedding/cache, chunker, quy tắc cũ (question_metrics) và bootstrap ghép cặp của nó.

Dữ liệu: data/prepared-76b/<bộ>/ (prepare_data.py --task76b). 9 cấu hình = {fixed, recursive, structure} x
{300, 500, 1000} ký tự, overlap 0, structure min_size 200. Mỗi câu hỏi tìm trong đoạn của 10 tài liệu (pool), quét
toàn bộ bằng cosine, không index (giống TASK-76).

Chỉ số
  - Quy tắc MỚI (chỉ cho chỉ số theo ngân sách): với ngân sách B ký tự, lấy đoạn theo thứ hạng; luôn lấy đoạn đầu;
    đoạn kế tiếp làm tổng VƯỢT B thì DỪNG HẲN (không bỏ qua để lấy đoạn sau). Một bằng chứng được TÌM THẤY nếu HỢP
    các đoạn đã lấy (cùng tài liệu với câu hỏi) phủ >= 50% số ký tự của nó.
  - Chính: Recall@2000c. Phụ: Recall@1000c, Recall@5000c (cùng quy tắc mới; KHÔNG so trực tiếp với Recall@5000c
    của TASK-76, quy tắc khác), Recall@5 và MRR@10 theo quy tắc CŨ của TASK-76 (một đoạn chứa >= 50%), số đoạn mỗi
    tài liệu, độ dài đoạn, độ trễ truy hồi (TB, p95), chi phí embedding mỗi cấu hình.
  - Chi phí mỗi cấu hình (điểm 4): ĐỦ token tiktoken của mọi đoạn của cấu hình đó, như thể không có cache (để so
    công bằng). Số tiền thực trả (sau cache) báo riêng: chế độ count = token chưa có trong cache; real = usage API.

Phân tích (bootstrap ghép cặp theo câu hỏi, 10.000 lần, seed 42): mỗi cấu hình so với fixed-1000 (mặc định hiện
tại); ảnh hưởng của cỡ (trong từng cách cắt, 300 và 500 so với 1000) và của cách cắt (trong từng cỡ, recursive và
structure so với fixed); độ lớn hai ảnh hưởng (khoảng chênh lớn nhất giữa các trung bình trong nhóm). Luật đổi mặc
định đã chốt: chỉ đổi khi một cấu hình có Recall@2000c CAO HƠN fixed-1000 với KTC không chứa 0 ở >= 2/3 bộ và không
kém hơn có ý nghĩa ở bộ còn lại; nhiều cấu hình đạt -> tổng chi phí embedding thấp nhất, rồi fixed < recursive <
structure. Không đạt -> giữ fixed-1000, báo "không phát hiện khác biệt".

Chế độ --embed: count (KHÔNG gọi API, đếm token bằng tiktoken), fake (vector giả, kiểm logic), real (qua LiteLLM,
cache sqlite dùng chung với TASK-76). Chưa có xác nhận trần chi phí của Hùng thì KHÔNG chạy real.

  experiments/rag/.venv/Scripts/python -I experiments/rag/eval_chunking_size.py --embed count
  experiments/rag/.venv/Scripts/python -I experiments/rag/eval_chunking_size.py --embed count --max-new 100
  experiments/rag/.venv/Scripts/python -I experiments/rag/eval_chunking_size.py --embed fake --datasets conditionalqa
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from eval_chunking import (  # noqa: E402
    DIM, MODEL, PRICE_PER_MTOK, RELEVANT_FRACTION, SEED, Embedder, chunk, paired_bootstrap, question_metrics,
    write_csv)

DATA = HERE / "data" / "prepared-76b"
DATASETS = ["qasper", "conditionalqa", "mlqa"]
METHODS = ["fixed", "recursive", "structure"]  # cũng là thứ tự "đơn giản" khi hòa
SIZES = [300, 500, 1000]
BUDGETS = (1000, 2000, 5000)
PRIMARY = "recall@2000c"
BASELINE = "fixed-1000"
# Thứ tự XỬ LÝ: 1000 trước (phần lớn đã có cache từ TASK-76), 500 sau cùng, để ở chế độ count phần token tăng thêm
# của các cấu hình 500 đúng bằng phần tiết kiệm được nếu áp bước "bỏ cỡ 500" của luật giảm chi phí.
ORDER = [1000, 300, 500]


def params_for(method: str, size: int) -> dict:
    p = {"size": size, "overlap": 0}
    if method == "structure":
        p["min_size"] = 200
    return p


CONFIGS = {f"{m}-{s}": (m, params_for(m, s)) for s in ORDER for m in METHODS}


def load(name: str, max_new: int | None):
    base = DATA / name
    docs = {}
    for line in open(base / "docs.jsonl", encoding="utf-8"):
        d = json.loads(line)
        docs[d["doc_id"]] = d["text"]
    questions = [json.loads(line) for line in open(base / "questions.jsonl", encoding="utf-8")]
    if max_new is not None:  # luật giảm chi phí: 200 cũ + max_new câu mới đầu tiên (thứ tự đã bốc ngẫu nhiên)
        old = [q for q in questions if q["sample"] == "task76"]
        new = [q for q in questions if q["sample"] == "new"][:max_new]
        questions = old + new
        keep = {d for q in questions for d in q["pool"]}
        docs = {d: t for d, t in docs.items() if d in keep}
    return docs, questions


def budget_recall(ranked, q, budget: int) -> float:
    """Quy tắc mới (đã đăng ký + điểm 3 Hùng chốt): luôn lấy đoạn đầu; đoạn làm tổng vượt `budget` thì dừng hẳn.
    Bằng chứng tìm thấy nếu hợp các đoạn đã lấy (cùng tài liệu) phủ >= 50% ký tự của nó."""
    spans, total, taken = [], 0, 0
    for doc_id, s, e, length in ranked:
        if taken and total + length > budget:
            break
        taken += 1
        total += length
        if doc_id == q["doc_id"]:
            spans.append((s, e))
    merged = []
    for s, e in sorted(spans):
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    found = 0
    for ev in q["evidence"]:
        need = RELEVANT_FRACTION * (ev["end"] - ev["start"])
        cov = sum(max(0, min(e, ev["end"]) - max(s, ev["start"])) for s, e in merged)
        found += cov >= need
    return found / len(q["evidence"])


def ci_mean(x: np.ndarray, n: int = 10_000) -> tuple[float, float]:
    rng = np.random.default_rng(SEED)
    means = x[rng.integers(0, len(x), size=(n, len(x)))].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def compare(a: np.ndarray, b: np.ndarray) -> dict:
    lo, hi = paired_bootstrap(a, b)
    return {"diff_mean": round(float((a - b).mean()), 4), "ci95": [round(lo, 4), round(hi, 4)],
            "better": lo > 0, "worse": hi < 0}


def run_dataset(name, embedder, configs, max_new, per_question, summary, tokens_log):
    docs, questions = load(name, max_new)
    n_new = sum(q["sample"] == "new" for q in questions)
    print(f"\n== {name}: {len(questions)} câu ({len(questions) - n_new} cũ + {n_new} mới), {len(docs)} tài liệu")
    before = embedder.needed_tokens
    q_vecs = embedder([q["question"] for q in questions])
    q_tokens = sum(embedder.tokens(q["question"]) for q in questions)
    tokens_log.append({"dataset": name, "part": "questions", "full_tokens": q_tokens,
                       "uncached_tokens": embedder.needed_tokens - before})
    primary = {}
    for cname in configs:
        method, params = CONFIGS[cname]
        chunks_by_doc = {d: chunk(text, method, params) for d, text in docs.items()}
        all_chunks = [(d, c) for d, cs in chunks_by_doc.items() for c in cs]
        full_tokens = sum(embedder.tokens(c.text) for _, c in all_chunks)
        before = embedder.needed_tokens
        vecs = embedder([c.text for _, c in all_chunks])
        uncached = embedder.needed_tokens - before
        tokens_log.append({"dataset": name, "part": cname, "full_tokens": full_tokens, "uncached_tokens": uncached})
        lengths = np.array([len(c.text) for _, c in all_chunks])
        print(f"  {cname:15} {len(all_chunks):6} đoạn, TB {lengths.mean():6.0f} ký tự, {full_tokens:>10,} token đủ"
              + (f", {uncached:>10,} token chưa có cache" if embedder.mode == "count" else ""))
        if embedder.mode == "count":
            continue
        mat = np.vstack(vecs).astype(np.float32)
        mat /= np.linalg.norm(mat, axis=1, keepdims=True)
        rows_of = {}
        for i, (d, _) in enumerate(all_chunks):
            rows_of.setdefault(d, []).append(i)
        meta = [(d, c.start_char, c.end_char, len(c.text)) for d, c in all_chunks]
        metrics, latencies = [], []
        for q, qv in zip(questions, q_vecs):
            rows = [r for d in q["pool"] for r in rows_of.get(d, [])]
            qv = qv / np.linalg.norm(qv)
            t0 = time.perf_counter()
            order = np.argsort(-(mat[rows] @ qv), kind="stable")
            latencies.append((time.perf_counter() - t0) * 1000)
            ranked = [meta[rows[i]] for i in order]
            old = question_metrics(ranked, q)  # quy tắc cũ của TASK-76
            m = {f"recall@{b}c": budget_recall(ranked, q, b) for b in BUDGETS}
            m["recall@5"] = old["recall@5"]
            m["mrr@10"] = old["mrr@10"]
            metrics.append(m)
            per_question.append({"dataset": name, "config": cname, "qid": q["qid"], "sample": q["sample"],
                                 **{k: round(v, 4) for k, v in m.items()}})
        x = np.array([m[PRIMARY] for m in metrics])
        primary[cname] = x
        lo, hi = ci_mean(x)
        summary.append({
            "dataset": name, "config": cname, "method": method, "size": params["size"], "questions": len(questions),
            **{k: round(float(np.mean([m[k] for m in metrics])), 4) for k in metrics[0]},
            f"{PRIMARY}_ci95_lo": round(lo, 4), f"{PRIMARY}_ci95_hi": round(hi, 4),
            "chunks": len(all_chunks), "chunks_per_doc": round(len(all_chunks) / len(docs), 2),
            "chunk_len_mean": round(float(lengths.mean()), 1), "chunk_len_median": int(np.median(lengths)),
            "embed_tokens_full": full_tokens, "embed_cost_full_usd": round(full_tokens / 1e6 * PRICE_PER_MTOK, 5),
            "latency_mean_ms": round(float(np.mean(latencies)), 3),
            "latency_p95_ms": round(float(np.percentile(latencies, 95)), 3)})
        print(f"    {PRIMARY}={x.mean():.3f} [{lo:.3f}; {hi:.3f}]  R@1000c={summary[-1]['recall@1000c']:.3f} "
              f"R@5000c={summary[-1]['recall@5000c']:.3f}  R@5(cũ)={summary[-1]['recall@5']:.3f}")
    return primary


def analyse(primary: dict[str, np.ndarray]) -> dict:
    out = {"vs_baseline": {c: compare(primary[c], primary[BASELINE]) for c in primary if c != BASELINE}}
    out["size_effect"] = {m: {s: compare(primary[f"{m}-{s}"], primary[f"{m}-1000"]) for s in (300, 500)}
                          for m in METHODS}
    out["method_effect"] = {s: {m: compare(primary[f"{m}-{s}"], primary[f"fixed-{s}"]) for m in METHODS[1:]}
                            for s in SIZES}
    size_range = {m: float(np.ptp([primary[f"{m}-{s}"].mean() for s in SIZES])) for m in METHODS}
    method_range = {s: float(np.ptp([primary[f"{m}-{s}"].mean() for m in METHODS])) for s in SIZES}
    out["magnitude"] = {"size_range_by_method": {k: round(v, 4) for k, v in size_range.items()},
                        "method_range_by_size": {str(k): round(v, 4) for k, v in method_range.items()},
                        "largest_size_effect": round(max(size_range.values()), 4),
                        "largest_method_effect": round(max(method_range.values()), 4)}
    return out


def decide(analyses: dict, cost_by_config: dict) -> dict:
    qualified = []
    for c in CONFIGS:
        if c == BASELINE:
            continue
        rows = [a["vs_baseline"][c] for a in analyses.values()]
        better = sum(r["better"] for r in rows)
        worse = sum(r["worse"] for r in rows)
        if better >= 2 and worse == 0:
            qualified.append(c)
    if not qualified:
        return {"qualified": [], "default": BASELINE, "note": "không phát hiện khác biệt: giữ fixed-1000"}
    best = min(qualified, key=lambda c: (cost_by_config[c], METHODS.index(CONFIGS[c][0])))
    return {"qualified": qualified, "default": best, "cost_full_tokens": {c: cost_by_config[c] for c in qualified}}


def plot(summary, out: pathlib.Path) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("  (chưa có matplotlib: bỏ qua hình; cài vào .venv rồi chạy lại phần vẽ)")
        return
    for name in sorted({r["dataset"] for r in summary}):
        fig, ax = plt.subplots(figsize=(5, 3.6))
        for m in METHODS:
            rows = sorted((r for r in summary if r["dataset"] == name and r["method"] == m), key=lambda r: r["size"])
            xs = [r["size"] for r in rows]
            ys = [r[PRIMARY] for r in rows]
            err = [[y - r[f"{PRIMARY}_ci95_lo"] for y, r in zip(ys, rows)],
                   [r[f"{PRIMARY}_ci95_hi"] - y for y, r in zip(ys, rows)]]
            ax.errorbar(xs, ys, yerr=err, marker="o", capsize=3, label=m)
        ax.set_xticks(SIZES)
        ax.set_xlabel("Cỡ đoạn (ký tự)")
        ax.set_ylabel("Recall@2.000 ký tự")
        ax.set_title(name)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out / f"recall2000c-{name}.png", dpi=150)
        plt.close(fig)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--embed", choices=["count", "fake", "real"], required=True)
    ap.add_argument("--datasets", default=",".join(DATASETS))
    ap.add_argument("--max-new", type=int, help="luật giảm chi phí: chỉ lấy N câu mới đầu tiên mỗi bộ (vd. 100)")
    ap.add_argument("--cache", default=str(HERE / "cache" / "embeddings.sqlite"))
    ap.add_argument("--out", help="mặc định experiments/rag/results/chunking-size-<embed>-<thời gian>")
    args = ap.parse_args()

    datasets = args.datasets.split(",")
    missing = [d for d in datasets if not (DATA / d / "questions.jsonl").exists()]
    if missing:
        sys.exit(f"Chưa có dữ liệu {missing}: chạy prepare_data.py --task76b trước.")
    embedder = Embedder(args.embed, pathlib.Path(args.cache))
    configs = list(CONFIGS)
    per_question, summary, tokens_log, primaries = [], [], [], {}
    for name in datasets:
        primaries[name] = run_dataset(name, embedder, configs, args.max_new, per_question, summary, tokens_log)

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = pathlib.Path(args.out or HERE / "results" / f"chunking-size-{args.embed}-{stamp}")
    out.mkdir(parents=True, exist_ok=True)
    full = sum(r["full_tokens"] for r in tokens_log)
    info = {"timestamp": stamp, "embed_mode": args.embed, "model": MODEL, "dim": DIM, "datasets": datasets,
            "max_new": args.max_new, "configs": {c: CONFIGS[c] for c in configs},
            "full_tokens_all": full, "full_cost_usd_all": round(full / 1e6 * PRICE_PER_MTOK, 4),
            "tokens_by_part": tokens_log}
    if args.embed == "count":
        need = embedder.needed_tokens
        saving_500 = sum(r["uncached_tokens"] for r in tokens_log if r["part"].endswith("-500"))
        info.update({"uncached_texts": len(embedder.needed_texts), "uncached_tokens": need,
                     "estimated_cost_usd": round(need / 1e6 * PRICE_PER_MTOK, 4),
                     "estimated_cost_usd_without_size_500": round((need - saving_500) / 1e6 * PRICE_PER_MTOK, 4)})
        (out / "count.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nTOKEN ĐỦ (mọi cấu hình + câu hỏi, như thể không cache): {full:,} -> ${full / 1e6 * PRICE_PER_MTOK:.4f}")
        print(f"CẦN GỌI API (chưa có trong cache): {len(embedder.needed_texts):,} đoạn/câu, {need:,} token "
              f"-> ~${info['estimated_cost_usd']:.4f}  (bỏ cỡ 500: ~${info['estimated_cost_usd_without_size_500']:.4f})")
        print(f"-> {out / 'count.json'}")
        return

    analyses = {name: analyse(p) for name, p in primaries.items()}
    cost_by_config = {c: sum(r["full_tokens"] for r in tokens_log if r["part"] == c) for c in configs}
    decision = {"rule": "dang-ky-76b.md: hơn fixed-1000 (KTC không chứa 0) ở >= 2/3 bộ, không kém có ý nghĩa ở bộ còn lại",
                "per_dataset": analyses, "decision": decide(analyses, cost_by_config)}
    write_csv(out / "summary.csv", summary)
    write_csv(out / "per_question.csv", per_question)
    (out / "decision.json").write_text(json.dumps(decision, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.embed == "real":
        info.update({"api_requests": embedder.calls, "api_tokens": embedder.api_tokens,
                     "cost_usd": round(embedder.api_tokens / 1e6 * PRICE_PER_MTOK, 5)})
    else:
        info["note"] = "fake = vector giả, chỉ kiểm logic, KHÔNG phải kết quả"
    (out / "run_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    plot(summary, out)
    print(f"\nMẶC ĐỊNH: {decision['decision']['default']}  (đạt luật: {decision['decision']['qualified']})")
    print(f"results -> {out}")


if __name__ == "__main__":
    main()
