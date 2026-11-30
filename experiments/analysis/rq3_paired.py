"""RQ3: hieu so GHEP CAP theo vong (cung vong, 2 duong chay lien tiep) + CI 95% bootstrap + p50/p95.
Doc file do experiments/scripts/rq3_latency.py (raw_ms). Khong goi API.
Chay: python experiments/analysis/rq3_paired.py experiments/results/rq3-latency-<ts>.json
"""
import json, random, statistics, sys
from pathlib import Path

def pct(xs, q):
    s = sorted(xs); k = (len(s) - 1) * q; f = int(k); c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)

def ci(xs, stat, B=10000, seed=1):
    r = random.Random(seed); n = len(xs)
    v = sorted(stat([xs[r.randrange(n)] for _ in range(n)]) for _ in range(B))
    return v[int(.025 * B)], v[int(.975 * B) - 1]

raw = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["raw_ms"]
pairs = {"proxy_openai": ("litellm_openai", "direct_openai"),
         "proxy_anthropic": ("litellm_anthropic", "direct_anthropic"),
         "app_layer": ("mock_conduit", "mock_litellm")}
out = {}
for name, (a, b) in pairs.items():
    if len(raw[a]) != len(raw[b]):
        print("khong ghep cap duoc", name); continue
    d = [x - y for x, y in zip(raw[a], raw[b])]
    out[name] = {"n_pairs": len(d), "mean_delta_ms": round(statistics.mean(d), 1),
                 "mean_ci95": [round(v, 1) for v in ci(d, statistics.mean)],
                 "median_delta_ms": round(statistics.median(d), 1),
                 "median_ci95": [round(v, 1) for v in ci(d, statistics.median)],
                 "p95_a_ms": round(pct(raw[a], .95), 1), "p95_b_ms": round(pct(raw[b], .95), 1),
                 "p95_a_minus_p95_b_ms": round(pct(raw[a], .95) - pct(raw[b], .95), 1)}
print(json.dumps(out, indent=2))
Path(sys.argv[1]).with_suffix(".paired.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
