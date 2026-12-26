"""Thống kê dùng chung cho đánh giá RAG: bootstrap ghép cặp theo câu và hiệu chỉnh Holm."""
from __future__ import annotations

import numpy as np

SEED, N_BOOT = 42, 10_000


def paired(a, b, n: int = N_BOOT, seed: int = SEED) -> dict:
    """Chênh a - b trên cùng câu: trung bình, KTC 95% phần trăm vị và p hai phía suy từ phân phối bootstrap.
    KTC trùng với eval_chunking.paired_bootstrap (cùng seed). p nhỏ nhất báo được là 2/(n+1)."""
    d = np.asarray(a, float) - np.asarray(b, float)
    if d.ndim != 1 or not len(d):
        raise ValueError("cần hai dãy cùng độ dài, khác rỗng")
    means = d[np.random.default_rng(seed).integers(0, len(d), size=(n, len(d)))].mean(axis=1)
    p = 2 * (min((means <= 0).sum(), (means >= 0).sum()) + 1) / (n + 1)
    return {"n": len(d), "diff": float(d.mean()), "ci_low": float(np.percentile(means, 2.5)),
            "ci_high": float(np.percentile(means, 97.5)), "p": float(min(1.0, p))}


def holm(p_values: list[float]) -> list[float]:
    """p đã hiệu chỉnh Holm-Bonferroni, giữ thứ tự đầu vào."""
    order = sorted(range(len(p_values)), key=p_values.__getitem__)
    out, running = [0.0] * len(p_values), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[i]))
        out[i] = running
    return out
