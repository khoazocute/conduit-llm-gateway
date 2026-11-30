"""Phan tich bo sung cho thi nghiem 720 luot (TF-4, TF-5, TF-6 trong bao cao phan bien 24/11):

  1. CI 95% bootstrap THEO CUM CAU (giu 3 luot cua cung 1 cau trong 1 cum) cho ty le dat gop.
  2. Hieu so ghep cap theo cau giua tung cap proxy (bootstrap theo cau).
  3. Cong 80% theo tung bo de va do nhay nguong 80/85/90.
  4. Can tren chi phi embedding cua Bifrost (bo phan loai do kho goi text-embedding-3-small).

Khong goi API. Chay: python experiments/analysis/cluster_bootstrap.py
"""
from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MERGED = ROOT / "experiments/results/d14-full-720/merged.json"
PROMPTS = ROOT / "experiments/prompts/prompts.json"
OUT = ROOT / "experiments/results/d14-full-720/tables/cluster_bootstrap.json"
PROXIES = ["litellm", "bifrost", "portkey"]
B = 10000
SEED = 20261130
EMBED_USD_PER_TOKEN = 0.02 / 1_000_000  # text-embedding-3-small, gia niem yet


def load():
    recs = json.loads(MERGED.read_text(encoding="utf-8"))
    by = defaultdict(lambda: defaultdict(list))  # proxy -> prompt -> [0/1 x3]
    cat = {}
    for r in recs:
        ok = 1 if r.get("passed") is True else 0  # luot loi/chua cham tinh la sai (D7)
        by[r["proxy_name"]][r["prompt_id"]].append(ok)
        cat[r["prompt_id"]] = r["category"]
    return recs, by, cat


def rate(per_prompt, ids):
    tot = sum(len(per_prompt[i]) for i in ids)
    return sum(sum(per_prompt[i]) for i in ids) / tot


def ci(samples):
    s = sorted(samples)
    return s[int(0.025 * len(s))], s[int(0.975 * len(s)) - 1]


def main():
    recs, by, cat = load()
    ids = sorted(cat)
    rng = random.Random(SEED)
    out = {"n_prompts": len(ids), "n_calls": len(recs), "bootstrap_resamples": B, "seed": SEED}

    # 1. CI theo cum cau (resample cau voi hoan lai, giu 3 luot trong cum)
    boots = {p: [] for p in PROXIES}
    diffs = {("litellm", "bifrost"): [], ("litellm", "portkey"): [], ("bifrost", "portkey"): []}
    for _ in range(B):
        samp = [rng.choice(ids) for _ in ids]
        rs = {p: rate(by[p], samp) for p in PROXIES}
        for p in PROXIES:
            boots[p].append(rs[p])
        for a, b in diffs:
            diffs[(a, b)].append(rs[a] - rs[b])
    out["pooled"] = {
        p: {"rate": rate(by[p], ids), "ci95_cluster": ci(boots[p])} for p in PROXIES
    }
    out["paired_diff_cluster"] = {
        f"{a}-{b}": {"diff": rate(by[a], ids) - rate(by[b], ids), "ci95": ci(v)}
        for (a, b), v in diffs.items()
    }

    # 3. Cong theo bo de + do nhay nguong
    cats = sorted(set(cat.values()))
    out["per_benchmark"] = {
        p: {c: rate(by[p], [i for i in ids if cat[i] == c]) for c in cats} for p in PROXIES
    }
    out["threshold_sensitivity"] = {
        str(t): {
            "pass_pooled": [p for p in PROXIES if out["pooled"][p]["rate"] >= t],
            "pass_every_benchmark": [
                p for p in PROXIES if all(v >= t for v in out["per_benchmark"][p].values())
            ],
        }
        for t in (0.80, 0.85, 0.90)
    }

    # 4. Can tren chi phi embedding Bifrost: moi luot Bifrost embed 1 prompt (~chars/4 token)
    prompts = json.loads(PROMPTS.read_text(encoding="utf-8"))
    plen = {it["id"]: len(it["prompt"]) for items in prompts.values() for it in items}
    bif = [r for r in recs if r["proxy_name"] == "bifrost"]
    toks = [plen[r["prompt_id"]] / 4 for r in bif]
    emb_per_call = sum(toks) / len(toks) * EMBED_USD_PER_TOKEN
    ok = [r for r in bif if r["status"] == "success"]
    cost_ok = sum(r["cost"] for r in ok) / len(ok)
    out["bifrost_embedding_cost"] = {
        "assumption": "token ~ so ky tu / 4 (can tren, tieng Anh), gia 0,02 USD / 1 trieu token",
        "mean_prompt_tokens": sum(toks) / len(toks),
        "embedding_usd_per_call": emb_per_call,
        "mean_cost_per_query_usd": cost_ok,
        "increase_pct": 100 * emb_per_call / cost_ok,
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
