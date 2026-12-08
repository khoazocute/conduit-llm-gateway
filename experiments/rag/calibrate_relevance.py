"""H2 (tuần 07/12): hiệu chỉnh ngưỡng `max_distance` của module filter_relevance. KHÔNG gọi API.

Đăng ký trước (ghi vào docs/tasks/2026-12-07/log-hung.md trước khi chạy):
- Dữ liệu: TASK-76b (data/prepared-76b: qasper, conditionalqa, mlqa); embedding đọc từ cache/embeddings.sqlite
  (chế độ "count": thiếu cache thì dừng, không bao giờ gọi API).
- Khoảng cách = cosine distance (1 - cos), đúng toán tử `<=>` của pgvector mà kho vector của sản phẩm dùng.
- "Đúng tài liệu": câu hỏi của bộ X hỏi trên kho = pool 10 tài liệu của chính nó. Số đo = khoảng cách top-1.
- "Lạc chủ đề": câu hỏi của bộ X hỏi trên pool của một câu thuộc bộ Y khác (ghép theo thứ tự, cố định). Hai mức:
  khác bộ khác ngôn ngữ (qasper/conditionalqa tiếng Anh <-> mlqa tiếng Việt) và khác bộ cùng ngôn ngữ
  (qasper <-> conditionalqa). Mức thứ hai khó hơn vì cùng ngôn ngữ.
- Luật chọn ngưỡng (khóa trước): ngưỡng = phân vị 95 của khoảng cách top-1 "đúng tài liệu" gộp 3 bộ, làm tròn lên
  0,01; tức giữ >= 95% câu đúng tài liệu. Báo thêm tỉ lệ câu lạc chủ đề bị loại ở ngưỡng đó, theo từng mức.
  Không chọn ngưỡng để tối đa hóa việc loại câu lạc chủ đề (tránh chỉnh theo kết quả).

Chạy: python calibrate_relevance.py [--config structure-500]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import pathlib
import sys

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from eval_chunking import Embedder, chunk  # noqa: E402
import eval_chunking_size as ecs  # noqa: E402
from eval_chunking_size import CONFIGS  # noqa: E402

DATASETS = ["qasper", "conditionalqa", "mlqa"]  # ghi đè bằng --datasets
LANG = {"qasper": "en", "conditionalqa": "en", "mlqa": "vi"}
KEEP = 95.0  # giữ >= 95% câu đúng tài liệu


def top1(mat: np.ndarray, qv: np.ndarray, rows: list[int]) -> float:
    return float(1.0 - (mat[rows] @ (qv / np.linalg.norm(qv))).max())


def run(config: str, embedder: Embedder, datasets: list[str]):
    method, params = CONFIGS[config]
    side = {}
    for name in datasets:
        docs, questions = ecs.load(name, None)
        chunks_by_doc = {d: chunk(t, method, params) for d, t in docs.items()}
        all_chunks = [(d, c) for d, cs in chunks_by_doc.items() for c in cs]
        vecs = np.vstack(embedder([c.text for _, c in all_chunks])).astype(np.float32)
        vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
        rows_of: dict[str, list[int]] = {}
        for i, (d, _) in enumerate(all_chunks):
            rows_of.setdefault(d, []).append(i)
        q_vecs = embedder([q["question"] for q in questions])
        side[name] = (questions, vecs, rows_of, q_vecs)
    if embedder.mode == "count" and embedder.needed_tokens:
        sys.exit(f"Thiếu cache: {embedder.needed_tokens:,} token chưa có embedding; dừng (không gọi API).")

    in_domain, off = {}, {}
    for x in datasets:
        qs, mat, rows_of, qvecs = side[x]
        in_domain[x] = [top1(mat, qv, [r for d in q["pool"] for r in rows_of.get(d, [])]) for q, qv in zip(qs, qvecs)]
        for y in datasets:
            if y == x:
                continue
            ys, ymat, yrows, _ = side[y]
            got = []
            for i, (q, qv) in enumerate(zip(qs, qvecs)):
                pool = ys[i % len(ys)]["pool"]  # ghép cố định theo thứ tự, không bốc ngẫu nhiên
                got.append(top1(ymat, qv, [r for d in pool for r in yrows.get(d, [])]))
            off[(x, y)] = got
    return in_domain, off


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="fixed-1000", choices=list(CONFIGS))
    ap.add_argument("--datasets", default=",".join(DATASETS))
    ap.add_argument("--data", help="mặc định data/prepared-76b (cần prepare_data.py --task76b)")
    ap.add_argument("--embed", choices=["count", "fake"], default="count",
                    help="count = đọc cache, dừng nếu thiếu (mặc định); fake = vector giả, chỉ kiểm logic, KHÔNG phải kết quả")
    ap.add_argument("--cache", default=str(HERE / "cache" / "embeddings.sqlite"))
    ap.add_argument("--out")
    args = ap.parse_args()

    if args.data:
        ecs.DATA = pathlib.Path(args.data)
    datasets = args.datasets.split(",")
    in_domain, off = run(args.config, Embedder(args.embed, pathlib.Path(args.cache)), datasets)
    pooled = np.array([d for v in in_domain.values() for d in v])
    threshold = math.ceil(float(np.percentile(pooled, KEEP)) * 100) / 100

    def rate_above(vals) -> float:
        return float(np.mean(np.array(vals) > threshold))

    cross_lang = [v for (x, y), vs in off.items() if LANG[x] != LANG[y] for v in vs] or [float("nan")]
    same_lang = [v for (x, y), vs in off.items() if LANG[x] == LANG[y] for v in vs] or [float("nan")]
    result = {
        "embed_mode": args.embed, "datasets": datasets, "config": args.config, "keep_percent": KEEP, "threshold_max_distance": threshold,
        "in_domain": {"n": len(pooled), "mean": round(float(pooled.mean()), 4),
                      "p50": round(float(np.percentile(pooled, 50)), 4),
                      "p95": round(float(np.percentile(pooled, 95)), 4),
                      "kept_at_threshold": round(float(np.mean(pooled <= threshold)), 4),
                      "by_dataset": {k: {"n": len(v), "mean": round(float(np.mean(v)), 4),
                                         "p95": round(float(np.percentile(v, 95)), 4),
                                         "kept_at_threshold": round(float(np.mean(np.array(v) <= threshold)), 4)}
                                     for k, v in in_domain.items()}},
        "off_topic": {
            "different_language": {"n": len(cross_lang), "mean": round(float(np.mean(cross_lang)), 4),
                                   "p5": round(float(np.percentile(cross_lang, 5)), 4),
                                   "rejected_at_threshold": round(rate_above(cross_lang), 4)},
            "same_language": {"n": len(same_lang), "mean": round(float(np.mean(same_lang)), 4),
                              "p5": round(float(np.percentile(same_lang, 5)), 4),
                              "rejected_at_threshold": round(rate_above(same_lang), 4)},
            "by_pair": {f"{x}->{y}": {"n": len(v), "mean": round(float(np.mean(v)), 4),
                                      "rejected_at_threshold": round(rate_above(v), 4)}
                        for (x, y), v in off.items()}},
        "note": "Câu hỏi đúng tài liệu ở đây đều có bằng chứng trong pool; câu hỏi không trả lời được nhưng đúng chủ "
                "đề (Negative Rejection) KHÔNG nằm trong phép đo này và sẽ không bị lọc ngưỡng này bắt.",
    }
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = pathlib.Path(args.out or HERE / "results" / f"relevance-calibration-{args.config}-{stamp}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "calibration.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "distances.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["kind", "from", "pool_of", "top1_distance"])
        for k, v in in_domain.items():
            w.writerows(["in_domain", k, k, round(d, 5)] for d in v)
        for (x, y), v in off.items():
            w.writerows(["off_topic", x, y, round(d, 5)] for d in v)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
