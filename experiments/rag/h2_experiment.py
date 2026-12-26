"""H2 (21/12): kiểm giả thuyết về từ chối nhầm trên dữ liệu DEV (câu TASK-83, ngữ cảnh structure-500).

Mỗi nhánh chỉ đổi một yếu tố so với A1:
  A1  prompt sản phẩm hiện tại (đã có trong cache từ TASK-83)
  A2  giữ prompt, ngữ cảnh chỉ gồm các đoạn chứa bằng chứng chuẩn (chẩn đoán, có thông tin đặc quyền)
  A3  giữ prompt, chỉ giữ 3 đoạn đầu của đúng danh sách đã truy hồi
  A4  đổi một điều trong hợp đồng trả lời (điều 3)
  A5  bỏ datamarking và câu mô tả datamarking, giữ nguyên câu nhắc cuối
Nhóm câu (mỗi bộ riêng, seed 42): D từ chối dù đủ bằng chứng; C đủ bằng chứng và trả lời trúng; R ngẫu nhiên không
điều kiện (nhóm quyết định); W truy hồi trượt; N không có đáp án (chỉ Qasper). A2 chỉ chạy trên D và C.
Không chọn phương án bằng D. Luật giữ/bỏ nằm ở docs/tasks/2026-12-21/log-hung.md.
X: phân tích bổ sung CÓ CHỦ ĐÍCH (đăng ký 24/12 trước khi chạy): các câu nhóm A (người đọc AI) của MLQA nằm ngoài
mẫu D, chỉ chạy A1 (cache) và A2, không gộp vào D, không tham gia quyết định.

Chế độ: count (0 USD, đếm lượt chưa có trong cache) | offline (chỉ đọc cache) | fake | real.
real bắt buộc có --max-calls và --max-usd, chỉ chạy sau khi Hùng xác nhận chi phí.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import pathlib
import random
import sys
from contextlib import closing

import eval_rag_e2e as e
import h2_diagnose as h
import rag_stats
from eval_chunking_size import budget_recall
from probe_context_offline import read_cache

SEED = 42
ARMS = ["A1", "A2", "A3", "A4", "A5"]
STAGES = {"1": ["A1", "A2", "A3"], "2": ["A4", "A5"], "all": ARMS}
SIZES = {"qasper": {"D": 12, "C": 12, "R": 40, "W": 0, "N": 40}, "mlqa": {"D": 20, "C": 20, "R": 60, "W": 10, "N": 0}}
TOP_K = 3
NOTES = h.OUT / "manual_notes_mlqa39.csv"
MODEL_NO_RETRY = {e.MODEL: {k: 0 for k in ("TimeoutErrorRetries", "RateLimitErrorRetries",
                                           "InternalServerErrorRetries")}}
# Ghi đè theo request để LiteLLM không tự retry ngầm (file cấu hình TASK-83 giữ nguyên). Đã thử bằng lỗi giả.
NO_RETRY = {"num_retries": 0, "model_group_retry_policy": MODEL_NO_RETRY}
OLD_RULE = "3. Nếu các đoạn không có đáp án: chỉ nói rõ là tài liệu không có thông tin này."
NEW_RULE = ("3. Trước khi kết luận là không có, đọc lại từng đoạn trích: đáp án có thể được diễn đạt khác câu hỏi, chỉ "
            "nằm trong một câu của một đoạn, hoặc cần nối đại từ với câu đứng trước. Chỉ khi không đoạn nào có đáp án "
            "mới nói rõ là tài liệu không có thông tin này.")
PLAIN_HEADER = e.java_text_block(e.REFERENCE_CONTEXT_JAVA.read_text(encoding="utf-8"), "HEADER")


def triples(chunks):
    return [(it["doc"], it["index"], it["text"]) for it in chunks]


def plain_context(chunks) -> str:
    """Như ReferenceContext.format nhưng không datamark: header thường, giữ CLOSING và hợp đồng."""
    out = [PLAIN_HEADER, "\n<reference_context>\n"]
    for src, idx, text in triples(chunks):
        body = e._FAKE_TOKEN.sub("[tag removed]", e._FRAME.sub("[tag removed]", text))
        out.append(f'<excerpt source="{src}" index="{idx}">\n{body}\n</excerpt>\n')
    out.append("</reference_context>\n" + e.PRODUCT["closing"] + "\n" + e.PRODUCT["contract"])
    return "".join(out)


def chunks_for(arm: str, q: dict, picked: list[dict], ranked: list[dict]) -> list[dict]:
    if arm == "A2":
        gold = sorted((it for it in ranked if e.overlap_with_evidence(it, q) > 0), key=lambda it: it["start"])
        return e.select(gold, e.BUDGET)
    return picked[:TOP_K] if arm == "A3" else picked


def evidence_coverage(chunks: list[dict], q: dict, text: str) -> float:
    """Tỷ lệ ký tự KHÔNG PHẢI khoảng trắng (cách cắt bỏ khoảng trắng ở chỗ nối đoạn) được phủ của đoạn bằng chứng bị phủ ÍT nhất (1.0 = mọi bằng chứng có đủ từng chữ)."""
    worst = 1.0
    for ev in q["evidence"]:
        covered = set()
        for it in chunks:
            if it["doc"] == q["doc_id"]:
                covered.update(range(max(it["start"], ev["start"]), min(it["end"], ev["end"])))
        need = [i for i in range(ev["start"], ev["end"]) if not text[i].isspace()]
        if need:
            worst = min(worst, sum(i in covered for i in need) / len(need))
    return worst


def context_for(arm: str, q: dict, picked: list[dict], ranked: list[dict]) -> str:
    if arm in ("A1", "A2", "A3"):
        return e.reference_context(triples(chunks_for(arm, q, picked, ranked)))
    if arm == "A4":
        ctx = e.reference_context(triples(picked))
        if ctx.count(OLD_RULE) != 1:
            raise ValueError("Không còn điều 3 trong ReferenceContext.java, cập nhật lại nhánh A4")
        return ctx.replace(OLD_RULE, NEW_RULE)
    if arm == "A5":
        return plain_context(picked)
    raise ValueError(arm)


def sample(rows: dict, ds: str) -> dict[str, set[str]]:
    """Nhóm -> tập qid. Một câu có thể thuộc nhiều nhóm; lời gọi chỉ tính một lần."""
    mine = sorted((r for (d, c, _), r in rows.items() if d == ds and c == h.CONFIG and r["answerable"]),
                  key=lambda r: r["qid"])
    pools = {
        "D": [r["qid"] for r in mine if r["ctx_recall"] == 1 and r["refused"]],
        "C": [r["qid"] for r in mine if r["ctx_recall"] == 1 and not r["refused"] and r["gold_in_answer"]],
        "R": [r["qid"] for r in mine],
        "W": [r["qid"] for r in mine if r["ctx_recall"] == 0],
        "N": sorted(qid for (d, c, qid) in rows if d == e.UNANSWERABLE and c == h.CONFIG) if ds == "qasper" else [],
    }
    rng = random.Random(SEED)
    return {g: set(rng.sample(pool, min(SIZES[ds][g], len(pool)))) for g, pool in pools.items()}


def plan(arms: list[str]) -> tuple[list[dict], dict]:
    """Danh sách lời gọi (mỗi (bộ, câu, nhánh) một dòng) và đáp án để chấm."""
    rows = h.load_rows()
    groups = {ds: sample(rows, ds) for ds in SIZES}
    jobs, gold = [], {}
    with NOTES.open(encoding="utf-8", newline="") as fh:
        notes = {r["qid"]: r["reader_group"][0] for r in csv.DictReader(fh)}
    groups["mlqa"]["X"] = {qid for qid, g in notes.items() if g == "A"} - groups["mlqa"]["D"]
    with closing(read_cache()) as db:
        for name, q, ranked, docs in h.rank_pools(db):
            ds = "qasper" if name == e.UNANSWERABLE else name
            mine = [g for g, ids in groups[ds].items() if q["qid"] in ids and (g == "N") == (name == e.UNANSWERABLE)]
            if not mine:
                continue
            picked = e.select(ranked, e.BUDGET)
            for arm in arms:
                tags = "".join(mine)
                if arm == "A2":
                    tags = "".join(g for g in mine if g in "DCX")
                elif mine == ["X"] and arm != "A1":
                    continue
                if not tags:
                    continue
                ctx = context_for(arm, q, picked, ranked)
                used = chunks_for(arm, q, picked, ranked)
                answerable = name != e.UNANSWERABLE
                jobs.append({"dataset": ds, "qid": q["qid"], "arm": arm, "groups": tags,
                             "messages": e.build_messages(q["question"], ctx), "kept": True,
                             "question": q["question"], "reader_group": notes.get(q["qid"], ""),
                             "n_chunks": len(used), "context_chars": sum(it["len"] for it in used),
                             "ctx_recall": round(budget_recall([h.span_of(it) for it in used], q, 10 ** 9), 4)
                             if answerable else None,
                             "evidence_coverage": round(evidence_coverage(used, q, docs[q["doc_id"]]), 4) if answerable else None})
            gold[ds, q["qid"]] = q.get("answers") or []
    return jobs, gold


def estimate(jobs: list[dict], llm: e.LLM) -> dict:
    import tiktoken
    enc = tiktoken.get_encoding("o200k_base")
    seen, out = set(), {}
    for j in jobs:
        key, _ = e.LLM.request(j["messages"], e.ANSWER_MAX_TOKENS)
        cell = out.setdefault((j["dataset"], j["arm"]), {"jobs": 0, "calls": 0, "tokens_in": 0, "tokens_out": 0})
        cell["jobs"] += 1
        if key in seen or llm.has(key):
            continue
        seen.add(key)
        cell["calls"] += 1
        cell["tokens_in"] += sum(len(enc.encode_ordinary(m["content"])) + 4 for m in j["messages"])
        cell["tokens_out"] += 40
    for cell in out.values():
        cell["usd"] = round((cell["tokens_in"] * e.LLM_PRICE_IN + cell["tokens_out"] * e.LLM_PRICE_OUT) / 1e6, 4)
    return out


class Budget:
    """Trần lượt và trần tiền tính theo TỪNG LẦN GỬI (kể cả thử lại), lưu vào sổ để chạy lại không đếm lại từ 0.
    Trước khi gửi: giữ chỗ chi phí xấu nhất (token vào ước lượng + đủ max_tokens ra). Gửi lỗi thì không hoàn chỗ.
    Chạy tuần tự nên không có request đang bay ngoài cái vừa giữ chỗ."""

    def __init__(self, ledger: pathlib.Path, max_calls: int, max_usd: float, count_tokens):
        self.path, self.max_calls, self.max_usd, self.count = ledger, max_calls, max_usd, count_tokens
        self.state = json.loads(ledger.read_text(encoding="utf-8")) if ledger.exists() else {
            "attempts": 0, "usd": 0.0, "hidden_retries": 0}
        self.reserved = 0.0

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.state), encoding="utf-8")

    def on_attempt(self, body: dict):
        worst = (self.count(body["messages"]) * 1.1 * e.LLM_PRICE_IN + body["max_tokens"] * e.LLM_PRICE_OUT) / 1e6
        if self.state["attempts"] + 1 > self.max_calls or self.state["usd"] + worst > self.max_usd:
            raise SystemExit(f"DỪNG trước khi gửi: {self.state['attempts']}/{self.max_calls} lượt, "
                             f"{self.state['usd']:.4f}/{self.max_usd} USD. Kết quả đã có nằm trong cache.")
        self.state["attempts"] += 1
        self.state["usd"] += worst
        self.reserved = worst
        self.save()

    def on_response(self, body: dict, headers, usage: dict):
        actual = (usage.get("prompt_tokens", 0) * e.LLM_PRICE_IN
                  + usage.get("completion_tokens", 0) * e.LLM_PRICE_OUT) / 1e6
        retries = int(headers.get("x-litellm-attempted-retries") or 0)
        self.state["usd"] += actual - self.reserved
        self.state["attempts"] += retries
        self.state["hidden_retries"] += retries
        self.save()
        if retries or headers.get("x-litellm-attempted-fallbacks", "0") != "0":
            raise SystemExit(f"DỪNG: LiteLLM tự retry/fallback dù đã tắt (retries={retries})")


def message_tokens(messages: list[dict]) -> int:
    import tiktoken
    enc = tiktoken.get_encoding("o200k_base")
    return sum(len(enc.encode_ordinary(m["content"])) + 4 for m in messages)


def preflight(jobs: list[dict], llm: e.LLM, max_calls: int, max_usd: float, spent: dict) -> None:
    """Chạy trước mọi lượt trả tiền: A1 phải có đủ trong cache, ngữ cảnh A2 phải đủ bằng chứng, dự toán trong trần."""
    cells = estimate(jobs, llm)
    missing_a1 = sum(c["calls"] for (_, arm), c in cells.items() if arm == "A1")
    if missing_a1:
        raise SystemExit(f"DỪNG: {missing_a1} câu A1 không có trong cache (A1 phải dùng lại cache)")
    short = [(j["dataset"], j["qid"]) for j in jobs if j["arm"] == "A2" and j["evidence_coverage"] < 1]
    if short:
        raise SystemExit(f"DỪNG: ngữ cảnh A2 thiếu bằng chứng ở {len(short)} câu, vd. {short[:3]}")
    calls, usd = sum(c["calls"] for c in cells.values()), sum(c["usd"] for c in cells.values())
    print(f"dự toán: {calls} lượt mới, {usd:.4f} USD; đã dùng {spent['attempts']} lượt, {spent['usd']:.4f} USD; "
          f"trần {max_calls} lượt, {max_usd} USD")
    if spent["attempts"] + calls > max_calls or spent["usd"] + usd > max_usd:
        raise SystemExit("DỪNG: dự toán vượt mức được duyệt")


def score(job: dict, result: dict, golds: list[str]) -> dict:
    answer, status, _ = e.resolve_answer(result["content"], job["kept"])
    row = {k: job[k] for k in ("dataset", "qid", "arm", "groups", "reader_group", "question", "n_chunks",
                               "context_chars", "ctx_recall", "evidence_coverage")}
    row.update(answer=answer, status=status, refused=int(status == "INSUFFICIENT_EVIDENCE"),
               prompt_tokens=result["prompt_tokens"], completion_tokens=result["completion_tokens"])
    if golds:
        f1, em = e.f1_em(answer, golds)
        row.update(f1=round(f1, 4), em=em, answer_recall=round(e.answer_recall(answer, golds), 4),
                   gold_in_answer=e.gold_in_answer(answer, golds))
    return row


def summarise(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Bảng theo (bộ, nhóm, nhánh) và các so ghép cặp với A1 trên nhóm R (Holm trong từng bộ và chỉ số)."""
    table, tests = [], []
    for ds in SIZES:
        by = {a: {r["qid"]: r for r in rows if r["dataset"] == ds and r["arm"] == a} for a in ARMS}
        for g in "DCRWNX":
            for arm in ARMS:
                sel = [r for r in by[arm].values() if g in r["groups"]]
                if not sel:
                    continue
                avg = lambda k: round(sum(r[k] for r in sel) / len(sel), 4) if k in sel[0] else None  # noqa: E731
                table.append({"dataset": ds, "group": g, "arm": arm, "n": len(sel), "refusal_rate": avg("refused"),
                              "answer_recall": avg("answer_recall"), "gold_in_answer": avg("gold_in_answer"),
                              "f1": avg("f1"), "prompt_tokens": avg("prompt_tokens")})
        for metric, group in (("answer_recall", "R"), ("refused", "R"), ("refused", "N")):
            family = []
            for arm in ("A3", "A4", "A5"):
                qids = sorted(q for q, r in by[arm].items() if group in r["groups"] and q in by["A1"])
                if not qids:
                    continue
                family.append({"dataset": ds, "arm": arm, "group": group, "metric": metric} | rag_stats.paired(
                    [by[arm][q][metric] for q in qids], [by["A1"][q][metric] for q in qids]))
            for t, adjusted in zip(family, rag_stats.holm([t["p"] for t in family])):
                t["p_holm"] = adjusted
            tests += family
    return table, tests


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["count", "offline", "fake", "real"], required=True)
    ap.add_argument("--stage", choices=list(STAGES), default="all")
    ap.add_argument("--llm-cache", default=str(e.HERE / "cache" / "llm.sqlite"))
    ap.add_argument("--max-calls", type=int)
    ap.add_argument("--max-usd", type=float)
    ap.add_argument("--ledger", default=str(e.HERE / "cache" / "h2-ledger.json"))
    ap.add_argument("--out")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if args.mode == "real" and (args.max_calls is None or args.max_usd is None):
        ap.error("--mode real bắt buộc có --max-calls và --max-usd đã được duyệt")

    jobs, gold = plan(STAGES[args.stage])
    llm = e.LLM(args.mode, pathlib.Path(args.llm_cache))
    if args.mode == "count":
        cells = estimate(jobs, llm)
        print(f"{'bộ':8}{'nhánh':7}{'việc':>6}{'lượt mới':>10}{'token vào':>11}{'token ra':>10}{'USD':>9}")
        for (ds, arm), c in sorted(cells.items()):
            print(f"{ds:8}{arm:7}{c['jobs']:6}{c['calls']:10}{c['tokens_in']:11}{c['tokens_out']:10}{c['usd']:9.4f}")
        total = {k: sum(c[k] for c in cells.values()) for k in ("jobs", "calls", "tokens_in", "tokens_out", "usd")}
        print("tổng", total["jobs"], "việc,", total["calls"], "lượt mới,", total["tokens_in"], "token vào,",
              total["tokens_out"], "token ra,", f"{total['usd']:.4f} USD")
        return

    rows, missing, stopped = [], 0, None
    budget = None
    if args.mode == "real":
        budget = Budget(pathlib.Path(args.ledger), args.max_calls, args.max_usd, message_tokens)
        preflight(jobs, llm, args.max_calls, args.max_usd, budget.state)
        llm.on_attempt, llm.on_response, llm.extra_body = budget.on_attempt, budget.on_response, NO_RETRY
        llm.max_attempts = 1
    for job in jobs:    # tuần tự: không có request song song nào vượt được trần
        try:
            rows.append(score(job, llm.complete(job["messages"], e.ANSWER_MAX_TOKENS), gold[job["dataset"], job["qid"]]))
        except e.CacheMiss:
            missing += 1
        except SystemExit as exc:    # trần ngân sách hoặc lỗi LLM: dừng hẳn, vẫn ghi phần đã có
            stopped = str(exc)
            break
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = pathlib.Path(args.out) if args.out else e.HERE / "results" / f"rag-h2-{args.mode}-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    table, tests = summarise(rows)
    for name, data in (("per_question.csv", rows), ("summary.csv", table), ("tests.csv", tests)):
        if data:
            e.write_csv(out / name, data)
    info = {"mode": args.mode, "stage": args.stage, "model": e.MODEL, "jobs": len(jobs), "scored": len(rows),
            "missing_from_cache": missing, "paid_calls": llm.calls, "cached": llm.cached, "stopped": stopped,
            "usd": round((llm.tokens_in * e.LLM_PRICE_IN + llm.tokens_out * e.LLM_PRICE_OUT) / 1e6, 4),
            "tokens_in": llm.tokens_in, "tokens_out": llm.tokens_out, "ledger": budget.state if budget else None,
            "request_overrides": NO_RETRY if budget else None,
            "A4_rule": NEW_RULE, "sizes": SIZES, "seed": SEED}
    (out / "run_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: info[k] for k in ("jobs", "scored", "missing_from_cache", "paid_calls", "usd", "stopped",
                                           "ledger")}, ensure_ascii=False), "->", out)


if __name__ == "__main__":
    main()
