"""Chạy eval_rag_e2e.py nguyên vẹn, chỉ quan sát: ghi mọi lượt gọi, lỗi HTTP, chi phí và dừng khi chạm trần.

Không đổi prompt, tham số, cache hay logic chấm. Dùng: python run83.py <thư mục kết quả> [tham số của script]
"""
import datetime as dt
import json
import os
import pathlib
import sys
import threading
import urllib.error
import urllib.request

REPO = pathlib.Path(r"f:\Le Hung\UIT\Nam 4\KLTN\conduit-llm-gateway")
sys.path.insert(0, str(REPO / "experiments" / "rag"))
import eval_chunking  # noqa: E402
import eval_rag_e2e as e2e  # noqa: E402

out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
STOP_USD = 2.30            # trần được phép 2,42; chừa phần embedding và các lượt đang bay
EMBED_USD_PER_MTOK = 0.02
lock = threading.Lock()
state = {"llm_in": 0, "llm_out": 0, "embed_tokens": 0, "paid": 0, "cached": 0, "http_errors": 0}
stamp = lambda: dt.datetime.now().isoformat(timespec="seconds")  # noqa: E731


def usd():
    return (state["llm_in"] * e2e.LLM_PRICE_IN + state["llm_out"] * e2e.LLM_PRICE_OUT
            + state["embed_tokens"] * EMBED_USD_PER_MTOK) / 1e6


def append(name, record):
    with open(out / name, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def progress():
    (out / "progress.json").write_text(json.dumps({**state, "usd": round(usd(), 4), "at": stamp()}), encoding="utf-8")


original_complete = e2e.LLM.complete


def complete(self, messages, max_tokens=150, json_mode=False):
    key, body = self.request(messages, max_tokens, json_mode)
    hit = self.has(key)
    if not hit and usd() >= STOP_USD:
        with lock:
            append("errors.jsonl", {"at": stamp(), "error": "BUDGET STOP", "usd": usd()})
            progress()
            os._exit(3)
    res = original_complete(self, messages, max_tokens, json_mode)
    with lock:
        if hit:
            state["cached"] += 1
        else:
            state["paid"] += 1
            state["llm_in"] += res["prompt_tokens"]
            state["llm_out"] += res["completion_tokens"]
        append("raw_calls.jsonl", {"at": stamp(), "key": key, "cached": hit,
                                   "kind": "judge" if json_mode else "answer", "request": body, "response": res})
        if (state["paid"] + state["cached"]) % 50 == 0:
            progress()
    return res


original_request = eval_chunking.Embedder._request


def embed_request(self, batch, found):
    before = self.api_tokens
    original_request(self, batch, found)
    with lock:
        state["embed_tokens"] += self.api_tokens - before
        append("embed_calls.jsonl", {"at": stamp(), "inputs": len(batch), "tokens": self.api_tokens - before})
        progress()


original_urlopen = urllib.request.urlopen


def urlopen(request, *a, **k):
    try:
        return original_urlopen(request, *a, **k)
    except Exception as exc:
        with lock:
            state["http_errors"] += 1
            append("errors.jsonl", {"at": stamp(), "url": request.full_url, "error": type(exc).__name__,
                                    "code": getattr(exc, "code", None), "message": str(exc)[:300]})
        raise


e2e.LLM.complete = complete
eval_chunking.Embedder._request = embed_request
urllib.request.urlopen = urlopen
sys.argv = ["eval_rag_e2e.py", "--out", str(out)] + sys.argv[2:]
print("start", stamp(), flush=True)
try:
    e2e.main()
finally:
    progress()
    print("end", stamp(), json.dumps({**state, "usd": round(usd(), 4)}), flush=True)
