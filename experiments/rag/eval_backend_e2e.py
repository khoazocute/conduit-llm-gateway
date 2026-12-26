"""Đánh giá RAG đầu-cuối QUA BACKEND JAVA (RAG_evolve.md mục 7): số đo là số của chính sản phẩm.

Khác eval_rag_e2e.py (TASK-83), script này không dựng lại pipeline bằng Python. Mỗi câu hỏi đi đúng đường của
người dùng thật: creator tạo agent + cấu hình RAG + nạp tài liệu -> admin duyệt -> buyer mua -> mở hội thoại mới ->
chat SSE (`RagPipeline`/`ChatService`, prompt `ReferenceContext`, luật `AnswerContract`, trừ credit thật).
Cách chấm giữ nguyên TASK-83 (gọi lại hàm của eval_rag_e2e.py / eval_chunking_size.py) để số so được với nhau.

Lấy số từ đâu:
- Câu trả lời, answer_status, grounded, nguồn trích, credit, latency_ms: sự kiện SSE `chunk`/`sources`/`done`.
- Ngữ cảnh đã truy hồi (Context Recall/Precision): `POST /agents/{id}/rag-config/retrieval-test` (không top_k), chạy
  đúng các bước bật của pipeline trước build_context; nếu không bị từ chối thì đối chiếu với nguồn trích của chat
  (`sources_match`). Chat không trả văn bản đoạn nên phải đi đường này.
- Vị trí ký tự của đoạn: backend không lưu. Tính lại bằng chính chunker của ai-service, rồi ĐỐI CHIẾU MD5 từng đoạn
  với `kb_chunks` sau khi nạp: lệch một đoạn là dừng (offset không đáng tin).
- Token vào/ra: bảng `usage_logs` (API không trả), đọc qua `docker exec conduit-postgres psql`.

Bố trí kho tài liệu (--corpus):
- pool (mặc định): mỗi câu một agent chứa đúng pool 10 tài liệu của câu đó, như TASK-76b/83 và tập dev. Embedding
  lặp lại theo pool (~0,48 USD cho tập test cuối), nạp ~5.000 file.
- shared: mỗi bộ một agent chứa mọi tài liệu của bộ (~0,04 USD). Truy hồi khó hơn nhiều (Qasper hỏi "they ..." trên
  162 bài), KHÔNG so được với số dev.

Lệnh (thư mục experiments/rag, cờ -I như các script khác):
  python -I eval_backend_e2e.py count  --data data/prepared-final --config configs/final-default.json [--config ...]
      0 USD, không cần backend: đếm token embedding khi nạp, số lượt và ước chi phí. Chạy trước để xin duyệt.
  python -I eval_backend_e2e.py setup  --data data/prepared-final --config configs/final-default.json [--max-q 5]
      Tạo 3 tài khoản + agent, nạp tài liệu (TỐN PHÍ EMBEDDING), duyệt, mua. Trạng thái: cache/backend-e2e-state.json
      (không commit), chạy lại thì làm tiếp phần dở. Không chat.
  python -I eval_backend_e2e.py run    --config configs/final-default.json [--max-q 5] [--judge-n 100] [--max-usd 1]
      Áp cấu hình lên mọi agent rồi chat (CÓ PHÍ). --resume <thư mục> để chạy tiếp sau khi lỗi, không chạy lại câu
      đã có. --no-chat: chỉ retrieval-test (chỉ tốn embedding câu hỏi), để kiểm đường đi.
  python -I eval_backend_e2e.py compare --base results/<mốc> --new results/<mới>
      Áp luật giữ/bỏ của RAG_evolve.md mục 6 (bootstrap ghép cặp 10.000 lần, seed 42). 0 USD.

Môi trường: CONDUIT_API (mặc định http://localhost:8081/api), MOCK_WEBHOOK_SECRET (như backend),
LITELLM_MASTER_KEY chỉ khi --judge-n > 0 (judge gọi thẳng LiteLLM như TASK-83, không qua sản phẩm).
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import hmac
import json
import os
import pathlib
import re
import secrets
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import uuid

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval_rag_e2e as e2e  # noqa: E402
from eval_chunking import PRICE_PER_MTOK, Embedder, chunk, paired_bootstrap, write_csv  # noqa: E402
from eval_chunking_size import budget_recall  # noqa: E402

STATE = HERE / "cache" / "backend-e2e-state.json"
ANSWERABLE_SETS = ["qasper", "mlqa"]
UNANSWERABLE_SET = "qasper_unanswerable"
SETS = ANSWERABLE_SETS + [UNANSWERABLE_SET]
SIZE_METHODS = {"auto", "fixed", "recursive", "structure"}   # như ChunkingParams.java: chunk_size -> size
WALLET_BALANCE = 100_000_000      # credit nạp sẵn cho buyer; thí nghiệm không đo phần thanh toán
RETRIEVAL_TEST_MAX_CHARS = 500    # giới hạn câu hỏi của retrieval-test (RetrievalTestRequest)
PRICE_IN, PRICE_OUT = e2e.LLM_PRICE_IN, e2e.LLM_PRICE_OUT
NR_MIN_GAIN = 0.05                # luật giữ: Negative Rejection tăng ít nhất 5 điểm phần trăm (RAG_evolve.md mục 6)


# ---------------------------------------------------------------------------------------------
# Dữ liệu, cấu hình, đoạn
# ---------------------------------------------------------------------------------------------
def load_set(data: pathlib.Path, name: str, max_q: int | None):
    docs, questions = {}, []
    with (data / name / "docs.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            d = json.loads(line)
            docs[d["doc_id"]] = d["text"]
    with (data / name / "questions.jsonl").open(encoding="utf-8") as fh:
        questions = [json.loads(line) for line in fh]
    return docs, questions[:max_q] if max_q else questions


def load_config(path: str) -> dict:
    cfg = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    for k in ("name", "instructions", "rag_config"):
        if k not in cfg:
            sys.exit(f"{path}: thiếu khóa {k}")
    return cfg


def ai_params(chunking: dict) -> tuple[str, dict]:
    """rag_config.chunking -> (method, params của ai-service), cùng cách đổi tên với ChunkingParams.java."""
    method, out = chunking["method"], {}
    for k, v in (chunking.get("params") or {}).items():
        if k == "chunk_size":
            out["size" if method in SIZE_METHODS else "max_size"] = v
        else:
            out[k] = v
    return method, out


def md5(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def chunk_map(docs: dict, chunking: dict) -> dict:
    """doc_id -> [{start, end, len, md5}] theo chỉ số đoạn, cắt bằng chunker của ai-service."""
    method, params = ai_params(chunking)
    if method in ("auto", "semantic"):
        sys.exit(f"chunking {method}: không tính lại offset tất định được; dùng fixed/recursive/structure.")
    return {d: [{"start": c.start_char, "end": c.end_char, "len": len(c.text), "md5": md5(c.text)}
                for c in chunk(text, method, params)] for d, text in docs.items()}


def file_name(doc_id: str) -> str:
    """Tên file ASCII an toàn cho multipart, duy nhất nhờ đuôi băm của doc_id."""
    ascii_ = unicodedata.normalize("NFKD", doc_id).encode("ascii", "ignore").decode()
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", ascii_).strip("._")[:60] or "doc"
    return f"{stem}-{hashlib.sha1(doc_id.encode('utf-8')).hexdigest()[:8]}.txt"


def agent_key(corpus: str, dataset: str, qid: str) -> str:
    return f"{dataset}::{qid}" if corpus == "pool" else dataset


# ---------------------------------------------------------------------------------------------
# HTTP + SQL
# ---------------------------------------------------------------------------------------------
class Api:
    """Gọi REST của backend theo vai; access token sống 20 phút nên gặp 401 thì đăng nhập lại một lần."""

    def __init__(self, base: str, users: dict, password: str):
        self.base, self.users, self.password = base.rstrip("/"), users, password
        self.tokens: dict[str, str] = {}
        self.lock = threading.Lock()

    def login(self, role: str) -> str:
        with self.lock:
            st, p = raw_call(self.base, "POST", "/auth/login",
                             body={"email": self.users[role], "password": self.password})
            if st != 200:
                sys.exit(f"login {role}: HTTP {st} {str(p)[:200]}")
            self.tokens[role] = p["access_token"]
            return self.tokens[role]

    def token(self, role: str) -> str:
        return self.tokens.get(role) or self.login(role)

    def call(self, method, path, role=None, body=None, raw=None, headers=None, timeout=60):
        st, p = raw_call(self.base, method, path, self.token(role) if role else None, body, raw, headers, timeout)
        if st == 401 and role:
            st, p = raw_call(self.base, method, path, self.login(role), body, raw, headers, timeout)
        return st, p


def raw_call(base, method, path, token=None, body=None, raw=None, headers=None, timeout=60):
    data = raw if raw is not None else (json.dumps(body, ensure_ascii=False).encode("utf-8")
                                        if body is not None else None)
    h = dict(headers or {})
    if body is not None:
        h["Content-Type"] = "application/json; charset=utf-8"
    if token:
        h["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(base + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8")
            return resp.status, (json.loads(text) if text.strip().startswith(("{", "[")) else text)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def expect(res, ok, what):
    st, p = res
    if st not in ok:
        raise RuntimeError(f"{what}: HTTP {st} {str(p)[:300]}")
    return p


def multipart(field: str, filename: str, content: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: text/plain; charset=utf-8\r\n\r\n").encode()
    return head + content + f"\r\n--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


SEP = "\x1f"


def sql(statement: str) -> list[list[str]]:
    """psql không qua shell; mọi giá trị chèn vào câu lệnh là UUID hoặc chuỗi đã kiểm (dollar-quote)."""
    out = subprocess.run(["docker", "exec", "-i", "conduit-postgres", "psql", "-U", "conduit", "-d", "conduit",
                          "-v", "ON_ERROR_STOP=1", "-q", "-At", "-F", SEP],
                         input=statement.encode("utf-8"), check=True, capture_output=True)
    return [line.split(SEP) for line in out.stdout.decode("utf-8").splitlines() if line]


def dollar_quote(text: str) -> str:
    tag = "$q" + secrets.token_hex(4) + "$"
    assert tag not in text
    return f"{tag}{text}{tag}"


def check_uuid(value: str) -> str:
    return str(uuid.UUID(value))


# ---------------------------------------------------------------------------------------------
# Trạng thái (agent đã tạo), lưu sau mỗi bước để chạy lại thì làm tiếp
# ---------------------------------------------------------------------------------------------
class State:
    def __init__(self, path: pathlib.Path, data: dict):
        self.path, self.data, self.lock = path, data, threading.Lock()

    @classmethod
    def load(cls, path: pathlib.Path) -> "State":
        if not path.exists():
            sys.exit(f"Chưa có {path}: chạy setup trước.")
        return cls(path, json.loads(path.read_text(encoding="utf-8")))

    def save(self) -> None:
        with self.lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)


def create_users(api_base: str, run_id: str) -> tuple[dict, dict, str]:
    password = secrets.token_urlsafe(16)
    users, ids = {}, {}
    for role in ("creator", "admin", "buyer"):
        email = f"final.{role}.{run_id}@conduit.dev"
        body = {"email": email, "password": password, "full_name": f"RAG final {role}"}
        if role == "creator":
            body["role"] = "creator"
        p = expect(raw_call(api_base, "POST", "/auth/register", body=body), {200, 201}, f"register {role}")
        ids[role] = check_uuid(p["user"]["id"])
        users[role] = email
    sql(f"UPDATE users SET role='admin' WHERE id='{ids['admin']}';")
    return users, ids, password


def wait_ready(api: Api, agent_id: str, expected: int, timeout_s: int = 900) -> list[dict]:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        kbs = expect(api.call("GET", f"/agents/{agent_id}/knowledge-base", "creator"), {200}, "list kb")
        if len(kbs) == expected and all(k["status"] in ("ready", "failed") for k in kbs):
            return kbs
        time.sleep(2)
    raise RuntimeError(f"agent {agent_id}: tài liệu chưa nạp xong sau {timeout_s}s")


def setup_agent(api: Api, state: State, key: str, info: dict, docs: dict, files: dict, cmap: dict,
                cfg: dict, secret: str) -> None:
    """Một agent: tạo -> rag_config -> nạp + đối chiếu MD5 -> gửi duyệt -> duyệt -> mua. Làm tiếp từ bước dở."""
    if info.get("stage") == "published":
        return
    if not info.get("agent_id"):
        p = expect(api.call("POST", "/agents", "creator", body={
            "title": f"RAG final {info['dataset']} {info['n']:04d}",
            "introduction": "Agent thử của tập test RAG cuối (experiments/rag/eval_backend_e2e.py).",
            "instructions": cfg["instructions"], "price_vnd": 0, "default_credit_granted": 0}),
            {200, 201}, f"create agent {key}")
        info["agent_id"] = check_uuid(p["id"])
        state.save()
    aid = info["agent_id"]
    if info.get("stage") in (None, "created"):
        expect(api.call("PUT", f"/agents/{aid}/rag-config", "creator", body=cfg["rag_config"]), {200},
               f"rag-config {key}")
        # Nạp: tối đa 3 lần cho file failed (hàng đợi nạp của backend đầy thì file bị đánh failed).
        have = {k["file_name"]: k for k in expect(api.call("GET", f"/agents/{aid}/knowledge-base", "creator"),
                                                   {200}, "list kb")}
        for attempt in range(3):
            for d in info["docs"]:
                name = files[d]
                if name in have and have[name]["status"] != "failed":
                    continue
                if name in have:
                    expect(api.call("DELETE", f"/agents/{aid}/knowledge-base/{have[name]['id']}", "creator"),
                           {204}, f"delete failed kb {name}")
                body, ctype = multipart("file", name, docs[d].encode("utf-8"))
                expect(api.call("POST", f"/agents/{aid}/knowledge-base", "creator", raw=body,
                                headers={"Content-Type": ctype}, timeout=120), {202}, f"upload {name}")
            kbs = wait_ready(api, aid, len(info["docs"]))
            have = {k["file_name"]: k for k in kbs}
            if all(k["status"] == "ready" for k in kbs):
                break
        else:
            raise RuntimeError(f"agent {key}: còn file failed sau 3 lần nạp")
        want_method = cfg["rag_config"]["chunking"]["method"]
        bad = [k["file_name"] for k in kbs if (k.get("chunking_used") or {}).get("method") != want_method]
        if bad:
            raise RuntimeError(f"agent {key}: chunking_used khác {want_method}: {bad[:3]}")
        verify_chunks(aid, info["docs"], files, cmap)
        info["stage"] = "ready"
        state.save()
    if info["stage"] == "ready":
        expect(api.call("POST", f"/agents/{aid}/submit", "creator"), {200}, f"submit {key}")
        expect(api.call("POST", f"/admin/agents/{aid}/approve", "admin"), {200}, f"approve {key}")
        info["stage"] = "approved"
        state.save()
    if info["stage"] == "approved":
        p = expect(api.call("POST", f"/agents/{aid}/purchases", "buyer", body={"payment_method": "mock"}),
                   {200, 201}, f"purchase {key}")["purchase"]
        if p["payment_status"] != "paid":   # agent giá 0 được ghi paid ngay; phòng khi đổi giá thì đi webhook
            wh = json.dumps({"transaction_ref": p["transaction_ref"], "result": "success"},
                            separators=(",", ":")).encode()
            sig = hmac.new(secret.encode(), wh, hashlib.sha256).hexdigest()
            expect(api.call("POST", "/payments/webhook/mock", raw=wh,
                            headers={"Content-Type": "application/json", "X-Webhook-Signature": sig}),
                   {200}, f"webhook {key}")
        info["stage"] = "published"
        state.save()


def verify_chunks(agent_id: str, doc_ids: list[str], files: dict, cmap: dict) -> None:
    """Đoạn sản phẩm lưu phải trùng từng đoạn chunker cục bộ (MD5 văn bản), không thì offset vô nghĩa."""
    rows = sql(f"SELECT source_file, chunk_index, md5(chunk_text) FROM kb_chunks "
               f"WHERE agent_id='{check_uuid(agent_id)}' AND conversation_id IS NULL;")
    got = {(f, int(i)): h for f, i, h in rows}
    want = {(files[d], i): c["md5"] for d in doc_ids for i, c in enumerate(cmap[d])}
    if got != want:
        diff = sorted(set(got.items()) ^ set(want.items()))[:3]
        raise RuntimeError(f"agent {agent_id}: đoạn trong kb_chunks khác chunker cục bộ "
                           f"({len(got)} so với {len(want)} đoạn), ví dụ {diff}")


# ---------------------------------------------------------------------------------------------
# Chat SSE và chấm một câu
# ---------------------------------------------------------------------------------------------
def parse_sse(lines) -> dict:
    """Dòng SSE -> {answer, sources, grounded, answer_status, done, error}. Sự kiện `chunk` có thể đến nhiều lần."""
    out = {"answer": [], "sources": None, "grounded": None, "answer_status": None, "done": None, "error": None}
    event, data = None, []

    def flush():
        if not data:
            return
        payload = json.loads("\n".join(data))
        if event == "chunk":
            out["answer"].append(payload.get("delta", ""))
        elif event == "sources":
            out["sources"] = payload.get("sources")
            out["grounded"], out["answer_status"] = payload.get("grounded"), payload.get("answer_status")
        elif event == "done":
            out["done"] = payload.get("message") or {}
        elif event == "error":
            out["error"] = payload.get("message") or str(payload)

    for raw in lines:
        line = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        line = line.rstrip("\r\n")
        if not line:
            flush()
            event, data = None, []
        elif line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].lstrip())
    flush()
    out["answer"] = "".join(out["answer"])
    return out


def chat(api: Api, agent_id: str, question: str) -> tuple[dict, float, str]:
    conv = expect(api.call("POST", "/conversations", "buyer", body={"agent_id": agent_id}), {200, 201},
                  "open conversation")["id"]
    body = json.dumps({"content": question}, ensure_ascii=False).encode("utf-8")
    for attempt in range(2):
        req = urllib.request.Request(f"{api.base}/conversations/{conv}/messages", data=body, method="POST",
                                     headers={"Content-Type": "application/json; charset=utf-8",
                                              "Accept": "text/event-stream",
                                              "Authorization": f"Bearer {api.token('buyer')}"})
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                res = parse_sse(resp)
            return res, round(time.perf_counter() - t0, 3), conv
        except urllib.error.HTTPError as exc:
            if exc.code == 401 and attempt == 0:
                api.login("buyer")
                continue
            return {"answer": "", "sources": None, "grounded": None, "answer_status": None, "done": None,
                    "error": f"HTTP {exc.code} {exc.read()[:200]!r}"}, round(time.perf_counter() - t0, 3), conv
    raise AssertionError("unreachable")


def usage_of(message_id: str | None) -> tuple[int | None, int | None]:
    if not message_id:
        return None, None
    rows = sql(f"SELECT token_input, token_output FROM usage_logs WHERE message_id='{check_uuid(message_id)}' "
               f"AND status='success' ORDER BY created_at DESC LIMIT 1;")
    return (int(rows[0][0]), int(rows[0][1])) if rows else (None, None)


def score(q: dict, dataset: str, answerable: bool, hits: list[dict], res: dict, secs: float,
          file_doc: dict, cmap: dict, tokens: tuple, truncated: bool) -> tuple[dict, list[dict]]:
    """Một dòng kết quả, cùng tên cột và cách tính như eval_rag_e2e.make_row. Trả kèm đoạn (có offset)."""
    picked, text_mismatch = [], 0
    for h in hits:
        doc = file_doc[h["source_file"]]
        c = cmap[doc][h["chunk_index"]]
        text_mismatch += md5(h["text"]) != c["md5"]
        picked.append({"doc": doc, "start": c["start"], "end": c["end"], "len": c["len"], "text": h["text"],
                       "distance": h.get("distance")})
    done = res.get("done") or {}
    status = done.get("answer_status") or res.get("answer_status")
    answer = done.get("content") if done.get("content") is not None else res["answer"]
    refused = status == "INSUFFICIENT_EVIDENCE"
    chat_src = done.get("rag_sources") if done else res.get("sources")
    hit_keys = {(h["source_file"], h["chunk_index"]) for h in hits}
    src_keys = {(s["source_file"], s["chunk_index"]) for s in chat_src or [] if s.get("origin", "kb") != "web"}
    row = {"dataset": dataset, "qid": q["qid"], "answerable": answerable, "answer": answer,
           "status": status or "NONE", "refused": refused,
           "soft_refusal": bool(not refused and e2e._SOFT_REFUSAL.search(answer or "")),
           "grounded": done.get("grounded", res.get("grounded")),
           "gated": int(not hits), "n_chunks": len(picked), "context_chars": sum(p["len"] for p in picked),
           "prompt_tokens": tokens[0], "completion_tokens": tokens[1],
           "credit_charged": done.get("credit_charged"), "latency_ms": done.get("latency_ms"),
           "wall_seconds": secs, "model_used": done.get("model_used"), "message_id": done.get("id"),
           "error": res.get("error") or "", "question_truncated": truncated,
           "hit_text_mismatch": text_mismatch,
           # Khi đã trả lời, nguồn chat phải đúng tập đoạn retrieval-test trả (cùng pipeline, cùng câu hỏi).
           "sources_match": None if refused or not hits else src_keys == hit_keys}
    if "split" in q:
        row.update({"split": q["split"], "n_annotators": q["n_annotators"]})
    if answerable:
        f1, em = e2e.f1_em(answer or "", q["answers"])
        ov = [e2e.overlap_with_evidence(p, q) for p in picked]
        spans = [(p["doc"], p["start"], p["end"], p["len"]) for p in picked]
        row.update({"f1": round(f1, 4), "em": em,
                    "ctx_recall": round(budget_recall(spans, q, 10 ** 9), 4) if picked else 0.0,
                    "ctx_precision": round(sum(o > 0 for o in ov) / len(picked), 4) if picked else None,
                    "useful_char_ratio": round(min(1.0, sum(ov) / max(1, row["context_chars"])), 4)
                    if picked else None})
    return row, picked


# ---------------------------------------------------------------------------------------------
# Lệnh
# ---------------------------------------------------------------------------------------------
def plan(data: pathlib.Path, corpus: str, max_q: int | None):
    """[(key, dataset, n, [doc_ids])] và câu hỏi theo bộ, theo cách bố trí kho."""
    agents, per_set = {}, {}
    for ds in SETS:
        docs, qs = load_set(data, ds, max_q)
        per_set[ds] = (docs, qs)
        for i, q in enumerate(qs):
            key = agent_key(corpus, ds, q["qid"])
            if key not in agents:
                agents[key] = {"dataset": ds, "n": i if corpus == "pool" else 0,
                               "docs": list(q["pool"]) if corpus == "pool" else sorted(docs)}
    return agents, per_set


def cmd_count(args) -> None:
    cfgs = [load_config(c) for c in args.config]
    emb = Embedder("count", HERE / "cache" / "embeddings.sqlite")   # chỉ dùng để đếm token, không gọi API
    agents, per_set = plan(pathlib.Path(args.data), args.corpus, args.max_q)
    doc_tokens = {ds: {d: emb.tokens(t) for d, t in docs.items()} for ds, (docs, _) in per_set.items()}
    embed_tok = sum(doc_tokens[a["dataset"]][d] for a in agents.values() for d in a["docs"])
    uploads = sum(len(a["docs"]) for a in agents.values())
    n_q = sum(len(qs) for _, qs in per_set.values())
    n_ans = sum(len(per_set[ds][1]) for ds in ANSWERABLE_SETS)
    # Token vào ước theo đúng khuôn prompt sản phẩm (datamarking ˆ làm tăng token) trên ~5.000 ký tự của chính tài
    # liệu chứa câu hỏi, cộng lượt system và câu hỏi.
    cm = {ds: chunk_map(docs, cfgs[0]["rag_config"]["chunking"]) for ds, (docs, _) in per_set.items()}
    est_in = 0
    for ds, (docs, qs) in per_set.items():
        for q in qs:
            ctx, total = [], 0
            for i, c in enumerate(cm[ds][q["doc_id"]]):
                if ctx and total + c["len"] > 5000:
                    break
                ctx.append(("doc.txt", i, docs[q["doc_id"]][c["start"]:c["end"]]))
                total += c["len"]
            est_in += emb.tokens(e2e.reference_context(ctx)) + emb.tokens(cfgs[0]["instructions"]) \
                + emb.tokens(q["question"]) + 12
    print(json.dumps({"corpus": args.corpus, "agents": len(agents), "uploads": uploads,
                      "embed_tokens_ingest": embed_tok, "embed_usd_ingest": round(embed_tok / 1e6 * PRICE_PER_MTOK, 4),
                      "questions": n_q}, ensure_ascii=False, indent=1))
    total = embed_tok / 1e6 * PRICE_PER_MTOK
    for cfg in cfgs:
        llm_usd = (est_in * PRICE_IN + n_q * args.est_out * PRICE_OUT) / 1e6
        judge_calls = 2 * min(args.judge_n, n_ans) if args.judge_n else 0
        judge_usd = judge_calls * (1800 * PRICE_IN + 150 * PRICE_OUT) / 1e6
        total += llm_usd + judge_usd
        print(f"[{cfg['name']}] chat: {n_q} lượt gpt-4o-mini qua backend, ~{est_in / max(1, n_q):.0f} token vào/câu, "
              f"{args.est_out} token ra/câu -> {llm_usd:.3f} USD; embedding câu hỏi {2 * n_q} lượt (không đáng kể); "
              f"judge {judge_calls} lượt -> {judge_usd:.3f} USD")
    print(f"TỔNG ước tính (nạp 1 lần + {len(cfgs)} cấu hình): {total:.3f} USD")


def cmd_setup(args) -> None:
    cfg = load_config(args.config)
    data = pathlib.Path(args.data)
    agents, per_set = plan(data, args.corpus, args.max_q)
    if STATE.exists():
        state = State.load(STATE)
        d = state.data
        if (d["data"], d["corpus"], d["max_q"], d["chunking"]) != (str(data), args.corpus, args.max_q,
                                                                    cfg["rag_config"]["chunking"]):
            sys.exit(f"{STATE} là của lần setup khác (data/corpus/max_q/chunking). Xóa file nếu muốn làm lại.")
    else:
        run_id = dt.datetime.now().strftime("%Y%m%d%H%M%S")
        users, ids, password = create_users(args.api, run_id)
        state = State(STATE, {"run_id": run_id, "api": args.api, "users": users, "user_ids": ids,
                              "password": password, "data": str(data), "corpus": args.corpus, "max_q": args.max_q,
                              "chunking": cfg["rag_config"]["chunking"], "setup_config": args.config,
                              "files": {}, "agents": {}})
        STATE.parent.mkdir(parents=True, exist_ok=True)
    d = state.data
    for key, a in agents.items():
        d["agents"].setdefault(key, a)
    files, cmaps = {}, {}
    for ds, (docs, _) in per_set.items():
        files[ds] = {doc: file_name(doc) for doc in docs}
        if len(set(files[ds].values())) != len(docs):
            sys.exit(f"{ds}: trùng tên file sau khi làm sạch")
        cmaps[ds] = chunk_map(docs, cfg["rag_config"]["chunking"])
    d["files"] = files
    state.save()
    api = Api(args.api, d["users"], d["password"])
    secret = os.environ.get("MOCK_WEBHOOK_SECRET", "dev-only-mock-webhook-secret")
    todo = [(k, a) for k, a in d["agents"].items() if a.get("stage") != "published"]
    print(f"setup: {len(d['agents'])} agent, còn {len(todo)} chưa xong; {args.workers} agent song song")
    done = 0

    def one(item):
        key, info = item
        ds = info["dataset"]
        setup_agent(api, state, key, info, per_set[ds][0], files[ds], cmaps[ds], cfg, secret)
        return key

    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for fut in cf.as_completed([pool.submit(one, it) for it in todo]):
            key = fut.result()   # lỗi thì dừng hẳn; chạy lại setup sẽ làm tiếp từ bước dở
            done += 1
            if done % 10 == 0 or done == len(todo):
                print(f"  {done}/{len(todo)} agent xong (mới nhất {key})")
    print(f"setup xong -> {STATE}")


def apply_config(api: Api, state: State, cfg: dict) -> dict:
    """Mọi agent: PUT rag_config (chunking phải trùng lúc nạp) + đặt instructions bằng SQL (agent đã duyệt không
    sửa được qua API). Trả rag_config đã chuẩn hóa của backend (agent đầu tiên) để ghi vào run_info."""
    if cfg["rag_config"]["chunking"] != state.data["chunking"]:
        sys.exit("Cấu hình này đổi chunking so với lúc nạp: phải setup lại (chunking cố định khi tải tài liệu).")
    ids = [check_uuid(a["agent_id"]) for a in state.data["agents"].values() if a.get("stage") == "published"]
    if len(ids) != len(state.data["agents"]):
        sys.exit("Còn agent chưa setup xong: chạy setup trước.")
    normalized = None
    for aid in ids:
        p = expect(api.call("PUT", f"/agents/{aid}/rag-config", "creator", body=cfg["rag_config"]), {200},
                   f"rag-config {aid}")
        normalized = normalized or p.get("rag_config")
    id_list = ",".join(f"'{i}'" for i in ids)
    sql(f"UPDATE agents SET instructions={dollar_quote(cfg['instructions'])} WHERE id IN ({id_list});")
    sql(f"UPDATE credit_wallets SET balance=GREATEST(balance,{WALLET_BALANCE}) "
        f"WHERE user_id='{check_uuid(state.data['user_ids']['buyer'])}';")
    return normalized


def git_info() -> dict:
    def git(*a):
        return subprocess.run(["git", *a], cwd=HERE, capture_output=True, text=True).stdout.strip()
    return {"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain", "--", "."))}


def cmd_run(args) -> None:
    cfg = load_config(args.config)
    state = State.load(STATE)
    d = state.data
    if args.max_q and d["max_q"] and args.max_q > d["max_q"]:
        sys.exit(f"setup chỉ có {d['max_q']} câu/bộ")
    data = pathlib.Path(d["data"])
    api = Api(d.get("api", args.api), d["users"], d["password"])
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = pathlib.Path(args.resume) if args.resume else \
        HERE / "results" / f"backend-e2e-{cfg['name']}{'-nochat' if args.no_chat else ''}-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    rows_path = out / "rows.jsonl"
    done_keys = set()
    if rows_path.exists():
        with rows_path.open(encoding="utf-8") as fh:
            done_keys = {(r["dataset"], r["qid"]) for r in map(json.loads, fh) if not r["error"]}
    normalized = apply_config(api, state, cfg)
    file_doc = {ds: {f: doc for doc, f in fs.items()} for ds, fs in d["files"].items()}
    per_set = {ds: load_set(data, ds, args.max_q or d["max_q"]) for ds in SETS}
    cmaps = {ds: chunk_map(docs, d["chunking"]) for ds, (docs, _) in per_set.items()}
    jobs = [(ds, q) for ds in SETS for q in per_set[ds][1] if (ds, q["qid"]) not in done_keys]
    print(f"run [{cfg['name']}]: {len(jobs)} câu cần chạy ({len(done_keys)} đã có) -> {out}")
    lock, spent, errors, stop = threading.Lock(), [0.0], [0], threading.Event()

    def one(job):
        ds, q = job
        if stop.is_set():
            return None
        aid = d["agents"][agent_key(d["corpus"], ds, q["qid"])]["agent_id"]
        question = q["question"]
        truncated = len(question) > RETRIEVAL_TEST_MAX_CHARS
        rt = expect(api.call("POST", f"/agents/{aid}/rag-config/retrieval-test", "creator",
                             body={"question": question[:RETRIEVAL_TEST_MAX_CHARS]}), {200}, "retrieval-test")
        if args.no_chat:
            res, secs = {"answer": "", "sources": None, "grounded": None, "answer_status": None, "done": None,
                         "error": None}, 0.0
            tokens = (None, None)
        else:
            res, secs, _conv = chat(api, aid, question)
            tokens = usage_of((res.get("done") or {}).get("id"))
        row, picked = score(q, ds, ds != UNANSWERABLE_SET, rt["hits"], res, secs, file_doc[ds], cmaps[ds],
                            tokens, truncated)
        row["contexts"] = [p["text"] for p in picked]
        with lock:
            with rows_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            if row["error"]:
                errors[0] += 1
                print(f"  LỖI {ds}/{q['qid']}: {row['error'][:200]}")
                if errors[0] >= args.max_errors:
                    stop.set()
            if tokens[0] is not None:
                spent[0] += (tokens[0] * PRICE_IN + tokens[1] * PRICE_OUT) / 1e6
                if args.max_usd and spent[0] >= args.max_usd:
                    stop.set()
        return row

    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for i, _ in enumerate(pool.map(one, jobs), 1):
            if i % 25 == 0:
                print(f"  {i}/{len(jobs)}  chi phí chat {spent[0]:.4f} USD")
    if stop.is_set():
        print(f"DỪNG SỚM: {errors[0]} lỗi hoặc chạm trần {args.max_usd} USD. Chạy lại với --resume {out}")
    with rows_path.open(encoding="utf-8") as fh:
        rows = [r for r in map(json.loads, fh)]
    rows = list({(r["dataset"], r["qid"]): r for r in rows}.values())   # bản sau cùng của mỗi câu
    judge_info = judge_rows(rows, per_set, args) if args.judge_n and not args.no_chat else {}
    for r in rows:
        r.pop("contexts", None)
    summary = summarise(rows)
    write_csv(out / "per_question.csv", rows)
    write_csv(out / "summary.csv", summary)
    info = {"timestamp": stamp, "config_file": args.config, "config": cfg, "rag_config_normalized": normalized,
            "state": {k: d[k] for k in ("run_id", "data", "corpus", "max_q", "chunking")},
            "agents": len(d["agents"]), "questions": len(rows), "errors": sum(bool(r["error"]) for r in rows),
            "no_chat": args.no_chat, "chat_cost_usd_nominal": round(sum(
                ((r["prompt_tokens"] or 0) * PRICE_IN + (r["completion_tokens"] or 0) * PRICE_OUT)
                for r in rows) / 1e6, 4), "credit_charged_total": sum(r["credit_charged"] or 0 for r in rows),
            "sources_mismatch": sum(r["sources_match"] is False for r in rows),
            "hit_text_mismatch": sum(r["hit_text_mismatch"] for r in rows), "judge": judge_info, "git": git_info()}
    (out / "run_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    for s in summary:
        print("  " + "  ".join(f"{k}={v}" for k, v in s.items() if k in (
            "set", "n", "f1", "em", "ctx_recall", "refusal_rate", "unknown_status_rate", "latency_ms_mean")))
    print(f"-> {out}")


def judge_rows(rows: list[dict], per_set: dict, args) -> dict:
    """Faithfulness + Answer Relevancy như TASK-83: JUDGE_N câu đầu mỗi bộ có đáp án, bỏ câu bị từ chối."""
    llm = e2e.LLM("real", pathlib.Path(args.llm_cache))
    embedder = Embedder("real", pathlib.Path(args.cache))
    by_key = {(r["dataset"], r["qid"]): r for r in rows}
    pairs = []
    for ds in ANSWERABLE_SETS:
        for i, q in enumerate(per_set[ds][1]):
            r = by_key.get((ds, q["qid"]))
            if r is None:
                continue
            r["judged"] = i < args.judge_n
            pairs.append((r, (q, [{"text": t} for t in r.get("contexts") or []], None, None)))
    e2e.judge(llm, embedder, pairs, args.workers)
    return {"judge_n": args.judge_n, "paid_calls": llm.calls, "cached": llm.cached,
            "tokens_in": llm.tokens_in, "tokens_out": llm.tokens_out}


def summarise(rows: list[dict]) -> list[dict]:
    out = []
    for ds in ANSWERABLE_SETS + ["answerable_all", UNANSWERABLE_SET, UNANSWERABLE_SET + "_ge2"]:
        if ds == "answerable_all":
            sel = [r for r in rows if r["answerable"]]
        elif ds.endswith("_ge2"):
            sel = [r for r in rows if r["dataset"] == UNANSWERABLE_SET and (r.get("n_annotators") or 0) >= 2]
        else:
            sel = [r for r in rows if r["dataset"] == ds]
        sel = [r for r in sel if not r["error"]]
        if not sel:
            continue

        def m(k):
            vals = [float(r[k]) for r in sel if r.get(k) is not None]
            return round(float(np.mean(vals)), 4) if vals else None

        lat = [r["latency_ms"] for r in sel if r.get("latency_ms") is not None]
        item = {"set": ds, "n": len(sel), "refusal_rate": m("refused"), "soft_refusal_rate": m("soft_refusal"),
                "partial_rate": round(sum(r["status"] == "PARTIAL" for r in sel) / len(sel), 4),
                "unknown_status_rate": round(sum(r["status"] == "UNKNOWN" for r in sel) / len(sel), 4),
                "gated_rate": m("gated"), "n_chunks": m("n_chunks"), "context_chars": m("context_chars"),
                "prompt_tokens": m("prompt_tokens"), "completion_tokens": m("completion_tokens"),
                "credit_charged": m("credit_charged"), "latency_ms_mean": m("latency_ms"),
                "latency_ms_p95": round(float(np.percentile(lat, 95)), 1) if lat else None,
                "wall_seconds_mean": m("wall_seconds"),
                "cost_usd_per_q": round(((m("prompt_tokens") or 0) * PRICE_IN
                                         + (m("completion_tokens") or 0) * PRICE_OUT) / 1e6, 6)}
        if sel[0]["answerable"]:
            item.update({k: m(k) for k in ("f1", "em", "ctx_recall", "ctx_precision", "useful_char_ratio")})
            for k in ("faithfulness", "answer_relevancy"):
                vals = [r[k] for r in sel if r.get(k) is not None]
                item[k] = round(float(np.mean(vals)), 4) if vals else None
                item[k + "_n"] = len(vals)
        out.append(item)
    return out


# ---------------------------------------------------------------------------------------------
# So hai lần chạy theo luật RAG_evolve.md mục 6
# ---------------------------------------------------------------------------------------------
def read_rows(path: pathlib.Path) -> dict:
    import csv
    with (path / "per_question.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        if r["error"]:
            sys.exit(f"{path}: câu {r['dataset']}/{r['qid']} lỗi, chạy --resume cho đủ trước khi so.")
    return {(r["dataset"], r["qid"]): r for r in rows}


def compare(base: dict, new: dict) -> dict:
    if set(base) != set(new):
        sys.exit(f"Hai lần chạy khác tập câu ({len(base)} so với {len(new)}).")
    truth = lambda v: v in ("True", "true", "1", True)  # noqa: E731
    ans = sorted(k for k in base if truth(base[k]["answerable"]))
    una = sorted(k for k in base if not truth(base[k]["answerable"]))

    def diff(keys, col, conv=float):
        x = np.array([conv(new[k][col]) for k in keys], dtype=float)
        b = np.array([conv(base[k][col]) for k in keys], dtype=float)
        lo, hi = paired_bootstrap(x, b)
        return {"base": round(float(b.mean()), 4), "new": round(float(x.mean()), 4),
                "diff": round(float((x - b).mean()), 4), "ci95": [round(lo, 4), round(hi, 4)], "n": len(keys)}

    f1 = diff(ans, "f1")
    nr = diff(una, "refused", truth)
    fr = diff(ans, "refused", truth)
    by_ds = {ds: diff([k for k in ans if k[0] == ds], "f1") for ds in ANSWERABLE_SETS}
    # Luật (đăng ký trong RAG_evolve.md mục 6): bỏ nếu F1, NR hoặc FR kém đi có ý nghĩa; giữ nếu cận dưới CI95 của
    # chênh F1 > 0 hoặc NR tăng >= 5 điểm. "Kém có ý nghĩa": CI95 nằm hẳn về phía xấu.
    worse = {"f1": f1["ci95"][1] < 0, "negative_rejection": nr["ci95"][1] < 0, "false_refusal": fr["ci95"][0] > 0}
    better = {"f1": f1["ci95"][0] > 0, "negative_rejection_5pt": nr["diff"] >= NR_MIN_GAIN}
    verdict = "bỏ" if any(worse.values()) else ("giữ" if any(better.values()) else "không đổi (không đạt luật giữ)")
    return {"answer_f1": f1, "answer_f1_by_dataset": by_ds, "negative_rejection": nr, "false_refusal": fr,
            "worse_significant": worse, "keep_conditions": better, "verdict": verdict}


def cmd_compare(args) -> None:
    result = compare(read_rows(pathlib.Path(args.base)), read_rows(pathlib.Path(args.new)))
    result.update({"base": args.base, "new": args.new})
    out = pathlib.Path(args.new) / "compare.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))
    print(f"-> {out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    api_default = os.environ.get("CONDUIT_API", "http://localhost:8081/api")

    c = sub.add_parser("count")
    c.add_argument("--data", default=str(HERE / "data" / "prepared-final"))
    c.add_argument("--config", action="append", required=True)
    c.add_argument("--corpus", choices=["pool", "shared"], default="pool")
    c.add_argument("--max-q", type=int)
    c.add_argument("--est-out", type=int, default=40, help="token ra ước/câu (direct ~40; Chain-of-Note cao hơn)")
    c.add_argument("--judge-n", type=int, default=100)

    s = sub.add_parser("setup")
    s.add_argument("--data", default=str(HERE / "data" / "prepared-final"))
    s.add_argument("--config", required=True, help="lấy chunking + instructions ban đầu")
    s.add_argument("--corpus", choices=["pool", "shared"], default="pool")
    s.add_argument("--max-q", type=int)
    s.add_argument("--workers", type=int, default=2, help="agent nạp song song (hàng đợi nạp của backend: 20 file)")
    s.add_argument("--api", default=api_default)

    r = sub.add_parser("run")
    r.add_argument("--config", required=True)
    r.add_argument("--max-q", type=int)
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--judge-n", type=int, default=0)
    r.add_argument("--max-usd", type=float, help="dừng khi chi phí chat (theo usage_logs) chạm mức này")
    r.add_argument("--max-errors", type=int, default=5)
    r.add_argument("--no-chat", action="store_true", help="chỉ retrieval-test, không gọi LLM trả lời")
    r.add_argument("--resume", help="thư mục kết quả của lần chạy bị dừng")
    r.add_argument("--api", default=api_default)
    r.add_argument("--cache", default=str(HERE / "cache" / "embeddings.sqlite"))
    r.add_argument("--llm-cache", default=str(HERE / "cache" / "llm.sqlite"))

    p = sub.add_parser("compare")
    p.add_argument("--base", required=True)
    p.add_argument("--new", required=True)

    args = ap.parse_args()
    {"count": cmd_count, "setup": cmd_setup, "run": cmd_run, "compare": cmd_compare}[args.cmd](args)


if __name__ == "__main__":
    main()
