"""H3 (21/12): đánh giá RAG qua ĐÚNG API backend, mỗi bộ dữ liệu độc lập, cấu hình R0-R5.

Với mỗi (bộ, cấu hình): kiểm agent và kho đã nạp đúng cách cắt -> đặt cấu hình truy hồi thuần, gọi retrieval-test cho
mọi câu (truy hồi TRƯỚC cổng) -> đặt cấu hình thật, gọi retrieval-test (đoạn SAU cổng, lưu trước khi ChatService ẩn
nguồn lúc từ chối) -> mỗi câu một hội thoại mới, gửi qua chat thật.

Chế độ:
  count    không mạng: đếm lời gọi và trần chi phí
  mock     chạy toàn bộ luồng với backend giả (kiểm logic, KHÔNG phải kết quả)
  offline  không mạng: tính lại bảng từ raw.jsonl của một lần chạy trước (--out)
  real     gọi backend thật; bắt buộc --confirm-cost, --max-calls, --max-usd (chỉ sau khi Hùng duyệt)

Manifest (JSON):
  {"api": "http://localhost:8081/api", "model": "gpt-4o-mini",
   "datasets": {"qasper": {"data": ["data/prepared-83/qasper"],
                            "files": {"<tên file đã nạp>": "<doc_id>"},
                            "agents": {"R0": "<uuid>", "R1": "<uuid>", "R3": "<uuid>"}}},
   "rag_config": {"R2": {...}, "R3": {...}, "R4": {...}, "R5": {"qasper": {...}}}}
Bỏ "files" thì tên file phải là doc_id + đuôi. Tài khoản lấy từ biến môi trường RAG_EVAL_CREATOR_EMAIL/_PASSWORD
(chủ agent) và RAG_EVAL_BUYER_EMAIL/_PASSWORD (đã mua agent, đủ credit). Không ghi mật khẩu vào file.

"question_mode": "title+question" (chỉ Qasper, khai trong từng bộ hoặc --question-mode): ghép tên bài (dòng "# ..."
đầu tài liệu) vào câu hỏi; tìm trên TOÀN kho, không lọc theo mã bài. Tên bài là đầu vào được biết thêm.
R5 có thể khai ngắn: {"chunk_size": 300|500|1000, "disable": [...], "enable": [...]}; khi đó không đặt max_distance
(backend dùng ngưỡng theo cỡ đoạn).

Phân tích phụ (rag_secondary.py) ghi vào per_question.csv, secondary.csv; chấm LLM ở rag_judge.py.
R2-R4 cần tùy chọn BM25 và metadata của K2 (backend CHƯA có): mode real từ chối chạy khi manifest chưa khai
rag_config tương ứng. R5 chọn trên dev rồi khai trong manifest.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

import numpy as np

import eval_rag_e2e as e
import rag_secondary
import rag_stats
from eval_chunking import chunk
from eval_chunking_size import budget_recall

CONTEXT_CHARS, THRESHOLD = 5000, 0.67
CHAT_CEILING_USD = 0.0015        # trần một câu: ~4.000 token vào + 1.024 ra, cộng một lời gọi gợi ý khi từ chối
MAX_QUESTION_CHARS = 500         # giới hạn của RetrievalTestRequest
MAX_CONSECUTIVE_ERRORS = 3
R5_SIZES = (300, 500, 1000)
DEFAULT_API = "http://localhost:8081/api"    # application.yml: port 8081, context-path /api
PENDING_NOTE = "chờ K2 (backend chưa có tùy chọn này)"
BACKEND = e.HERE.parents[1] / "backend-gateway/src/main/java/com/conduit/backendgateway"
VERSIONED = ["rag/ReferenceContext.java", "rag/AnswerContract.java", "service/RagPipeline.java"]

# Cách cắt và cấu hình của từng mã (tasks.md mục 3). needs != None: cần tính năng của Khoa.
CONFIGS = {
    "R0": {"method": "fixed", "params": {"chunk_size": 1000, "overlap": 0}, "needs": None},
    "R1": {"method": "structure", "params": {"chunk_size": 500, "overlap": 0, "min_size": 200}, "needs": None},
    "R2": {"method": "structure", "params": {"chunk_size": 500, "overlap": 0, "min_size": 200}, "needs": "bm25"},
    "R3": {"method": "structure", "params": {"chunk_size": 500, "overlap": 0, "min_size": 200}, "needs": "metadata"},
    "R4": {"method": "structure", "params": {"chunk_size": 500, "overlap": 0, "min_size": 200}, "needs": "bm25+metadata"},
    "R5": {"method": None, "params": None, "needs": "chọn trên dev"},
}
MAIN_TESTS = [("R2", "R1", "ctx_recall"), ("R4", "R2", "ctx_recall"), ("R5", "R1", "answer_recall")]


class ApiError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(f"HTTP {status}: {message[:300]}")
        self.status = status


class Stop(RuntimeError):
    """Điều kiện dừng (trần lượt, trần tiền, lỗi liên tiếp, sai kho). Phần đã lưu được giữ."""


def default_rag_config(code: str) -> dict:
    c = CONFIGS[code]
    return {"kb_type": "vector", "chunking": {"method": c["method"], "params": c["params"]}, "top_k": 5,
            "pipeline": [
                {"step": "detect_language", "enabled": False},
                {"step": "rewrite_query", "enabled": False},
                {"step": "recall_memory", "enabled": False},
                {"step": "retrieve", "enabled": True, "params": {"context_chars": CONTEXT_CHARS}},
                {"step": "filter_relevance", "enabled": True, "params": {"max_distance": THRESHOLD, "gate_only": True}},
                {"step": "build_context", "enabled": True},
                {"step": "web_search", "enabled": True},
                {"step": "call_llm", "enabled": True}]}


def rag_config_for(manifest: dict, dataset: str, code: str) -> dict | None:
    """None = chưa chạy được (thiếu tính năng hoặc chưa chọn R5)."""
    override = manifest.get("rag_config", {}).get(code)
    if code == "R5" and override:
        override = override.get(dataset)
    if override and code == "R5" and "pipeline" not in override:
        return r5_config(override)
    if override:
        return override
    return default_rag_config(code) if CONFIGS[code]["needs"] is None else None


def r5_config(choice: dict) -> dict:
    """Dạng khai ngắn của R5: cỡ đoạn chọn trên dev và các bước bật/tắt; ngưỡng cổng để backend tự chọn theo cỡ."""
    unknown = set(choice) - {"chunk_size", "enable", "disable"}
    if unknown or choice.get("chunk_size") not in R5_SIZES:
        raise Stop(f"R5 khai sai: chunk_size phải thuộc {R5_SIZES}, khóa lạ: {sorted(unknown)}")
    config = default_rag_config("R1")
    config["chunking"]["params"] = {"chunk_size": choice["chunk_size"], "overlap": 0, "min_size": 200}
    disable = set(choice.get("disable", []))
    if "filter_relevance" in disable:
        disable.add("web_search")    # luật backend: web_search cần filter_relevance
    for step in config["pipeline"]:
        if step["step"] == "filter_relevance":
            step["params"] = {"gate_only": True}
        if step["step"] in choice.get("enable", []):
            step["enabled"] = True
        if step["step"] in disable:
            step["enabled"] = False
    return config


def enabled(config: dict, name: str) -> dict | None:
    """Bước đang bật (trả cả params), None nếu tắt."""
    return next((s for s in config["pipeline"] if s["step"] == name and s["enabled"]), None)


def pure_retrieval(config: dict) -> dict:
    """Cùng kho và ngân sách nhưng tắt mọi bước lọc hoặc gọi LLM (web_search phải tắt theo filter_relevance)."""
    out = copy.deepcopy(config)
    for step in out["pipeline"]:
        if step["step"] in ("rewrite_query", "recall_memory", "filter_relevance", "web_search"):
            step["enabled"] = False
    return out


def check_config(config: dict) -> None:
    for step in config["pipeline"]:
        if step["step"] == "recall_memory" and step["enabled"]:
            raise Stop("Cấu hình bật recall_memory: bộ nhớ chạy nền làm lệch câu sau và phát sinh phí")


def model_problem(manifest: dict, used: str | None) -> str | None:
    want = manifest.get("model", "gpt-4o-mini")
    if used and not used.startswith(want):
        return f"wrong_model: {used}, cần {want} (fallback, hoặc CHAT_DEFAULT_MODEL chưa đặt)"
    return None


# ---------------------------------------------------------------------------------------------
# Backend
# ---------------------------------------------------------------------------------------------
class HttpBackend:
    def __init__(self, base: str, usage_db: str | None = None):
        self.base, self.usage_db, self.tokens = base.rstrip("/"), usage_db, {}

    def _login(self, role: str) -> str:
        email = os.environ.get(f"RAG_EVAL_{role}_EMAIL")
        password = os.environ.get(f"RAG_EVAL_{role}_PASSWORD")
        if not email or not password:
            raise Stop(f"Thiếu RAG_EVAL_{role}_EMAIL / _PASSWORD")
        body = self._open("POST", "/auth/login", {"email": email, "password": password}, None, 30)
        return json.loads(body)["access_token"]

    def _open(self, method, path, payload, token, timeout) -> bytes:
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            raise ApiError(exc.code, exc.read().decode("utf-8", "replace")) from None

    def _call(self, role, method, path, payload=None, timeout=60) -> bytes:
        if role not in self.tokens:
            self.tokens[role] = self._login(role)
        try:
            return self._open(method, path, payload, self.tokens[role], timeout)
        except ApiError as exc:
            if exc.status != 401:    # 401 = bị chặn trước khi xử lý, gửi lại an toàn
                raise
            self.tokens[role] = self._login(role)
            return self._open(method, path, payload, self.tokens[role], timeout)

    def knowledge_base(self, agent_id):
        return json.loads(self._call("CREATOR", "GET", f"/agents/{agent_id}/knowledge-base"))

    def put_config(self, agent_id, config):
        return json.loads(self._call("CREATOR", "PUT", f"/agents/{agent_id}/rag-config", config))["rag_config"]

    def get_config(self, agent_id):
        return json.loads(self._call("CREATOR", "GET", f"/agents/{agent_id}/rag-config"))["rag_config"]

    def delete_config(self, agent_id):
        self._call("CREATOR", "DELETE", f"/agents/{agent_id}/rag-config")

    def retrieval_test(self, agent_id, question):
        # Cố ý KHÔNG gửi top_k: backend sẽ bỏ context_chars khi có top_k.
        body = self._call("CREATOR", "POST", f"/agents/{agent_id}/rag-config/retrieval-test", {"question": question})
        return json.loads(body)["hits"]

    def create_conversation(self, agent_id):
        return json.loads(self._call("BUYER", "POST", "/conversations", {"agent_id": agent_id}))["id"]

    def assistant_message(self, conversation_id):
        body = json.loads(self._call("BUYER", "GET", f"/conversations/{conversation_id}/messages"))
        items = body["items"]
        return next((m for m in items if m["role"] == "assistant"), None)

    def send(self, conversation_id, question):
        raw = self._call("BUYER", "POST", f"/conversations/{conversation_id}/messages", {"content": question}, 180)
        return parse_sse(raw.decode("utf-8"))

    def usage(self, message_id) -> dict:
        """usage_logs của tin nhắn (token, chi phí thượng nguồn). Cần --usage-db <tên container postgres>."""
        if not self.usage_db:
            return {}
        sql = ("SELECT token_input, token_output, cost_upstream FROM usage_logs WHERE message_id = "
               f"'{uuid.UUID(message_id)}'")
        done = subprocess.run(["docker", "exec", self.usage_db, "psql", "-U", "conduit", "-d", "conduit", "-At",
                               "-F", "|", "-c", sql], capture_output=True, text=True, timeout=30)
        fields = done.stdout.strip().split("|")
        if done.returncode or len(fields) != 3 or not fields[0]:
            return {}
        return {"token_input": int(fields[0]), "token_output": int(fields[1]), "cost_usd": float(fields[2] or 0)}


def parse_sse(text: str) -> dict:
    message, error = None, None
    for block in text.replace("\r\n", "\n").split("\n\n"):
        name, data = None, []
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].removeprefix(" "))
        if name == "done":
            message = json.loads("\n".join(data))["message"]
        elif name == "error":
            error = json.loads("\n".join(data)).get("message", "unknown")
    if error or message is None:
        raise ApiError(200, error or "stream kết thúc không có event done")
    return message


class MockBackend:
    """Backend giả trong bộ nhớ: cắt tài liệu bằng chunker thật, xếp hạng theo số từ chung. Chỉ để kiểm runner."""

    def __init__(self, manifest: dict, data: dict):
        self.data, self.manifest = data, manifest
        self.agent_data = {a: (ds, code) for ds, spec in manifest["datasets"].items()
                           for code, a in spec["agents"].items()}
        self.files = {ds: {v: k for k, v in spec.get("files", {}).items()} for ds, spec in manifest["datasets"].items()}
        self.configs, self.conversations, self.sent = {}, {}, 0

    def file_name(self, ds, doc_id):
        return self.files[ds].get(doc_id, doc_id + ".md")

    def get_config(self, agent_id):
        return self.configs.get(agent_id)

    def delete_config(self, agent_id):
        self.configs.pop(agent_id, None)

    def knowledge_base(self, agent_id):
        ds, code = self.agent_data[agent_id]
        chunking = (rag_config_for(self.manifest, ds, code) or default_rag_config("R1"))["chunking"]
        return [{"id": f"{agent_id}-{d}", "file_name": self.file_name(ds, d), "status": "ready", "created_at": "mock",
                 "chunking_used": dict(chunking)}
                for d in self.data[ds]["docs"]]

    def put_config(self, agent_id, config):
        self.configs[agent_id] = config
        return config

    def retrieval_test(self, agent_id, question):
        ds, _ = self.agent_data[agent_id]
        chunking = self.configs[agent_id]["chunking"]
        params = dict(chunking["params"])
        params["size"] = params.pop("chunk_size")
        words = set(e.normalize_answer(question).split())
        items = []
        for doc_id, text in self.data[ds]["docs"].items():
            for c in chunk(text, chunking["method"], params):
                overlap = len(words & set(e.normalize_answer(c.text).split()))
                items.append((-overlap, doc_id, c.index, c.text))
        picked = e.select([{"len": len(t), "doc": d, "i": i, "text": t, "o": o} for o, d, i, t in sorted(items)],
                          CONTEXT_CHARS)
        return [{"source_file": self.file_name(ds, p["doc"]), "chunk_index": p["i"], "text": p["text"],
                 "distance": round(1 / (1 - p["o"]), 4)} for p in picked]

    def create_conversation(self, agent_id):
        cid = f"conv-{len(self.conversations)}"
        self.conversations[cid] = {"agent": agent_id}
        return cid

    def assistant_message(self, conversation_id):
        return self.conversations[conversation_id].get("message")

    def send(self, conversation_id, question):
        self.sent += 1
        hits = self.retrieval_test(self.conversations[conversation_id]["agent"], question)
        message = {"id": str(uuid.uuid4()), "role": "assistant", "content": " ".join(hits[0]["text"].split()[:12]),
                   "answer_status": "ANSWERED", "model_used": "gpt-4o-mini-mock", "latency_ms": 1, "credit_charged": 0,
                   "rag_sources": [{"source_file": h["source_file"], "chunk_index": h["chunk_index"]} for h in hits]}
        self.conversations[conversation_id]["message"] = message
        return message

    def usage(self, message_id):
        return {"token_input": 1000, "token_output": 20, "cost_usd": 0.0}


# ---------------------------------------------------------------------------------------------
# Lưu trữ để chạy tiếp
# ---------------------------------------------------------------------------------------------
class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL)")

    def get(self, key):
        row = self.db.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO kv VALUES (?, ?)", (key, json.dumps(value, ensure_ascii=False)))
        self.db.commit()


def digest(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def code_version() -> str:
    return digest([(BACKEND / p).read_text(encoding="utf-8") for p in VERSIONED])


# ---------------------------------------------------------------------------------------------
# Dữ liệu và kho
# ---------------------------------------------------------------------------------------------
def read_jsonl(path: pathlib.Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def load_dataset(spec: dict) -> dict:
    docs, questions = {}, []
    for folder in spec["data"]:
        base = pathlib.Path(folder)
        base = base if base.is_absolute() else e.HERE / base
        for d in read_jsonl(base / "docs.jsonl"):
            if docs.setdefault(d["doc_id"], d["text"]) != d["text"]:
                raise Stop(f"Hai thư mục cho nội dung khác nhau của tài liệu {d['doc_id']}")
        for q in read_jsonl(base / "questions.jsonl"):
            if "answerable" not in q and "answers" not in q:
                # Không đoán: thiếu đáp án KHÔNG có nghĩa là câu không trả lời được (vd. prepared-76b).
                raise Stop(f"{base.name}: câu {q['qid']} không có nhãn answers/answerable")
            q.setdefault("answerable", bool(q.get("answers")))
            if spec.get("question_mode") == "title+question":
                title = docs[q["doc_id"]].split("\n", 1)[0]
                if not title.startswith("# "):
                    raise Stop(f"Tài liệu {q['doc_id']} không có dòng tên bài '# ...'")
                q["original_question"], q["question"] = q["question"], title[2:].strip() + " " + q["question"]
            elif spec.get("question_mode") not in (None, "original"):
                raise Stop(f"question_mode lạ: {spec['question_mode']}")
            questions.append(q)
    if len({q["qid"] for q in questions}) != len(questions):
        raise Stop("Trùng qid trong bộ câu hỏi")
    return {"docs": docs, "questions": questions}


def check_knowledge_base(kb: list[dict], spec: dict, docs: dict, config: dict) -> tuple[dict, str]:
    """Kho của agent phải đúng danh sách tài liệu, đã ready và được NẠP bằng đúng cách cắt của cấu hình (đổi cấu hình
    không lập lại chỉ mục cũ). Trả về (tên file -> doc_id, dấu vân tay kho)."""
    declared = spec.get("files") or {}
    mapping = {}
    for item in kb:
        name = item["file_name"]
        doc_id = declared.get(name, name.rsplit(".", 1)[0])
        if item["status"] != "ready":
            raise Stop(f"Tài liệu {name} chưa ready ({item['status']})")
        if doc_id not in docs:
            raise Stop(f"Kho có tài liệu ngoài danh sách: {name}")
        if doc_id in mapping.values():
            raise Stop(f"Kho nạp trùng tài liệu {doc_id}")
        used = item.get("chunking_used") or {}
        want, got = config["chunking"], used.get("params") or {}
        if used.get("method") != want["method"] or any(got.get(k) != v for k, v in want["params"].items()):
            raise Stop(f"Tài liệu {name} được nạp bằng {used.get('method')} {got}, cần {want}: phải nạp lại")
        mapping[name] = doc_id
    if set(mapping.values()) != set(docs):
        raise Stop(f"Kho thiếu {len(set(docs) - set(mapping.values()))} tài liệu so với danh sách")
    return mapping, digest(sorted((i["file_name"], i["created_at"], i.get("chunking_used")) for i in kb))


def locate(hit: dict, mapping: dict, chunks: dict, docs: dict, config: dict, cache: dict) -> tuple | None:
    """(doc_id, đầu, cuối, độ dài) của đoạn API trả về; None nếu không định vị được (không đoán)."""
    doc_id = mapping.get(hit["source_file"])
    if doc_id is None:
        return None
    if doc_id not in cache:
        params = dict(config["chunking"]["params"])
        params["size"] = params.pop("chunk_size")
        cache[doc_id] = chunk(docs[doc_id], config["chunking"]["method"], params)
    i, text = hit["chunk_index"], hit["text"]
    if i is not None and 0 <= i < len(cache[doc_id]) and cache[doc_id][i].text == text:
        start = cache[doc_id][i].start_char
    else:
        start = docs[doc_id].find(text)
        if start < 0 or docs[doc_id].find(text, start + 1) >= 0:
            return None
    return doc_id, start, start + len(text), len(text)


# ---------------------------------------------------------------------------------------------
# Chạy
# ---------------------------------------------------------------------------------------------
class Guard:
    def __init__(self, max_calls: int, max_usd: float):
        self.max_calls, self.max_usd = max_calls, max_usd
        self.calls, self.usd, self.errors = 0, 0.0, 0

    def before_chat(self):
        if self.calls >= self.max_calls:
            raise Stop(f"Đạt trần {self.max_calls} lượt chat")
        if self.usd + CHAT_CEILING_USD > self.max_usd:
            raise Stop(f"Sắp vượt trần {self.max_usd} USD (đã dùng khoảng {self.usd:.4f})")
        self.calls += 1
        self.usd += CHAT_CEILING_USD

    def settle(self, cost: float | None, refused: bool):
        """Thay phần đặt trước bằng chi phí thật; cost_usd không gồm lời gọi gợi ý nên cộng thêm khi từ chối."""
        if cost is not None:
            self.usd += cost + (0.0002 if refused else 0) - CHAT_CEILING_USD


def ask(backend, store: Store, key: str, agent_id: str, question: str, guard: Guard, retry_errors: bool) -> dict:
    """Một lượt chat, không bao giờ gửi lại câu đã gửi (lượt chat không idempotent: trừ credit, gọi LLM)."""
    saved = store.get(key)
    if saved and not (retry_errors and saved.get("error")):
        return saved
    pending = store.get("pending:" + key)
    if pending:
        message = backend.assistant_message(pending)
        if message and message.get("content"):
            record = {"conversation_id": pending, "message": message, "wall_seconds": None, "adopted": True}
        else:
            record = {"conversation_id": pending, "error": "unknown_outcome: đã gửi nhưng không thấy trả lời"}
        store.put(key, record)
        store.put("pending:" + key, None)
        if not (retry_errors and record.get("error")):
            return record
    guard.before_chat()
    conversation_id = backend.create_conversation(agent_id)
    store.put("pending:" + key, conversation_id)
    start = time.perf_counter()
    try:
        message = backend.send(conversation_id, question)
        record = {"conversation_id": conversation_id, "message": message,
                  "wall_seconds": round(time.perf_counter() - start, 3), "usage": backend.usage(message["id"])}
        guard.errors = 0
        guard.settle(record["usage"].get("cost_usd"), message.get("answer_status") == "INSUFFICIENT_EVIDENCE")
    except (ApiError, urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        record = {"conversation_id": conversation_id, "error": str(exc)[:300]}
        guard.errors += 1
    store.put(key, record)
    store.put("pending:" + key, None)
    if guard.errors >= MAX_CONSECUTIVE_ERRORS:
        raise Stop(f"{guard.errors} lỗi liên tiếp, lỗi cuối: {record['error']}")
    return record


def retrieve_all(backend, store: Store, agent: str, kb_print: str, effective: dict, version: str,
                 questions: list[dict]) -> dict:
    out = {}
    for q in questions:
        key = "ret:" + digest(agent, kb_print, effective, version, q["question"])
        found = store.get(key)
        if found is None:
            if len(q["question"]) > MAX_QUESTION_CHARS:
                found = {"error": "question_too_long_for_retrieval_test"}
            else:
                found = {"hits": backend.retrieval_test(agent, q["question"])}
            store.put(key, found)
        out[q["qid"]] = found
    return out


def retrieve_both(backend, store: Store, agent: str, kb_print: str, config: dict, version: str,
                  questions: list[dict]) -> tuple[dict, dict, dict]:
    """(trước cổng, sau cổng, cấu hình thực chạy). Để lại trên agent đúng cấu hình thật cho bước chat.
    Cổng gate_only không đổi danh sách khi còn ít nhất một đoạn, nên chỉ hỏi lại câu bị cổng chặn hết (đỡ một lần
    embedding mỗi câu). Lọc từng đoạn thì phải hỏi lại mọi câu."""
    effective = backend.put_config(agent, config)
    post = retrieve_all(backend, store, agent, kb_print, effective, version, questions)
    gate = enabled(effective, "filter_relevance")
    if gate is None:
        return dict(post), post, effective
    gate_only = bool((gate.get("params") or {}).get("gate_only"))
    again = [q for q in questions if "error" not in post[q["qid"]] and (not gate_only or not post[q["qid"]]["hits"])]
    pre = dict(post)
    if again:
        pure = backend.put_config(agent, pure_retrieval(config))
        pre.update(retrieve_all(backend, store, agent, kb_print, pure, version, again))
        backend.put_config(agent, config)
    return pre, post, effective


def restore_config(backend, store: Store, agent: str) -> None:
    saved = store.get("orig:" + agent)
    if saved is None:
        return
    try:
        if saved["config"] is None:
            backend.delete_config(agent)
        else:
            backend.put_config(agent, saved["config"])
        store.put("orig:" + agent, None)
    except (ApiError, urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        print(f"CẢNH BÁO: chưa khôi phục được cấu hình của agent {agent}: {exc}")


def run(manifest: dict, datasets: list[str], codes: list[str], backend, store: Store, guard: Guard,
        raw_path: pathlib.Path, retry_errors: bool = False, max_q: int | None = None) -> str | None:
    """Ghi raw.jsonl; trả về lý do dừng sớm (None nếu chạy hết)."""
    version = code_version()
    touched: list[str] = []
    with raw_path.open("w", encoding="utf-8") as raw:
        try:
            for ds in datasets:
                spec = manifest["datasets"][ds]
                data = load_dataset(spec)
                questions = data["questions"][:max_q]
                for code in codes:
                    config = rag_config_for(manifest, ds, code)
                    if config is None or code not in spec["agents"]:
                        print(f"  {ds} {code}: bỏ qua ({PENDING_NOTE if config is None else 'chưa khai agent'})")
                        continue
                    check_config(config)
                    agent = spec["agents"][code]
                    mapping, kb_print = check_knowledge_base(backend.knowledge_base(agent), spec, data["docs"], config)
                    if store.get("orig:" + agent) is None:    # lưu một lần, sống qua cả khi tiến trình bị giết
                        store.put("orig:" + agent, {"config": backend.get_config(agent)})
                    touched.append(agent)
                    pre_all, post_all, effective = retrieve_both(backend, store, agent, kb_print, config, version,
                                                                 questions)
                    cache = {}
                    for q in questions:
                        pre, post = pre_all[q["qid"]], post_all[q["qid"]]
                        record = {"dataset": ds, "config": code, "qid": q["qid"], "agent_id": agent,
                                  "effective_config": effective, "kb_fingerprint": kb_print, "question": q}
                        if "error" in pre or "error" in post:
                            record["error"] = pre.get("error") or post["error"]
                        elif not pre["hits"]:
                            # kho vector có tài liệu mà không trả đoạn nào = truy hồi lỗi ngầm (backend nuốt lỗi)
                            record["error"] = "empty_retrieval"
                        else:
                            for phase, found in (("pre", pre), ("post", post)):
                                record[f"{phase}_hits"] = found["hits"]
                                record[f"{phase}_spans"] = [
                                    locate(h, mapping, {}, data["docs"], effective, cache) for h in found["hits"]]
                            key = "chat:" + digest(ds, q["qid"], q["question"], agent, kb_print, effective, version,
                                                   manifest.get("model"), manifest.get("instructions_sha"),
                                                   [h["text"] for h in post["hits"]])
                            record |= ask(backend, store, key, agent, q["question"], guard, retry_errors)
                            wrong = model_problem(manifest, (record.get("message") or {}).get("model_used"))
                            if wrong:    # đánh dấu lỗi để không bị tính điểm và --retry-errors hỏi lại
                                record["error"] = wrong
                                store.put(key, {k: record[k] for k in ("conversation_id", "message", "error")})
                        raw.write(json.dumps(record, ensure_ascii=False) + "\n")
                        raw.flush()
                        if record.get("error", "").startswith("wrong_model"):
                            raise Stop(record["error"])
                    if check_knowledge_base(backend.knowledge_base(agent), spec, data["docs"], config)[1] != kb_print:
                        raise Stop(f"Kho của agent {agent} đã đổi trong lúc chạy, kết quả {ds} {code} không dùng được")
        except (Stop, ApiError, urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            return str(exc)
        finally:
            for agent in dict.fromkeys(touched):
                restore_config(backend, store, agent)
    return None


# ---------------------------------------------------------------------------------------------
# Xử lý kết quả
# ---------------------------------------------------------------------------------------------
def process(record: dict) -> dict:
    q, message = record["question"], record.get("message")
    row = {"dataset": record["dataset"], "config": record["config"], "qid": q["qid"],
           "answerable": q["answerable"], "error": record.get("error", "")}
    if "post_hits" in record:
        for phase in ("pre", "post"):
            spans = record[f"{phase}_spans"]
            row[f"{phase}_n_chunks"] = len(spans)
            row[f"{phase}_chars"] = sum(len(h["text"]) for h in record[f"{phase}_hits"])
            row[f"{phase}_unlocated"] = sum(s is None for s in spans)
            if q["answerable"] and q.get("evidence") and all(s is not None for s in spans):
                found = [tuple(s) for s in spans]
                row[f"{phase}_recall"] = round(budget_recall(found, q, 10 ** 9), 4) if found else 0.0
                row[f"{phase}_precision"] = None if not found else round(sum(
                    s[0] == q["doc_id"] and any(min(s[2], ev["end"]) > max(s[1], ev["start"]) for ev in q["evidence"])
                    for s in found) / len(found), 4)
                row[f"{phase}_right_doc"] = int(any(s[0] == q["doc_id"] for s in found))
        row["ctx_recall"], row["ctx_precision"] = row.get("post_recall"), row.get("post_precision")
        row["gated"] = int(not record["post_hits"])
        row.update(rag_secondary.retrieval_metrics(q, record["pre_spans"], record["post_spans"]))
    if message is None:
        return row
    answer, status = message.get("content") or "", message.get("answer_status")
    usage = record.get("usage") or {}
    row.update(answer=answer, status=status, refused=int(status == "INSUFFICIENT_EVIDENCE"),
               partial=int(status == "PARTIAL"), model=message.get("model_used"),
               wall_seconds=record.get("wall_seconds"), credit=message.get("credit_charged"),
               token_input=usage.get("token_input"), token_output=usage.get("token_output"),
               cost_usd=usage.get("cost_usd"))
    sent = message.get("rag_sources")
    if sent and "post_hits" in record:
        row["sources_match"] = int([(s["source_file"], s["chunk_index"]) for s in sent]
                                   == [(h["source_file"], h["chunk_index"]) for h in record["post_hits"]])
    row.update(rag_secondary.answer_metrics(q["answerable"], row["refused"], answer, row.get("ctx_recall")))
    if q["answerable"] and q.get("answers"):
        f1, em = e.f1_em(answer, q["answers"])
        row.update(f1=round(f1, 4), em=em, answer_recall=round(e.answer_recall(answer, q["answers"]), 4),
                   gold_in_answer=e.gold_in_answer(answer, q["answers"]))
    return row


def mean(rows, key):
    values = [r[key] for r in rows if r.get(key) is not None]
    return (round(float(np.mean(values)), 6), len(values)) if values else (None, 0)


def summarise(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    summary, tests = [], []
    for ds in dict.fromkeys(r["dataset"] for r in rows):
        mine = [r for r in rows if r["dataset"] == ds]
        for code in dict.fromkeys(r["config"] for r in mine):
            sel = [r for r in mine if r["config"] == code]
            done = [r for r in sel if not r["error"]]           # lỗi kỹ thuật không tính là từ chối
            yes, no = [r for r in done if r["answerable"]], [r for r in done if not r["answerable"]]
            item = {"dataset": ds, "config": code, "n": len(sel), "errors": len(sel) - len(done),
                    "n_answerable": len(yes), "n_unanswerable": len(no)}
            for key in ("ctx_recall", "ctx_precision", "pre_recall", "pre_right_doc", "f1", "em", "answer_recall",
                        "gold_in_answer"):
                item[key], item[key + "_n"] = mean(yes, key)
            item["false_refusal"] = mean(yes, "refused")[0]
            item["negative_rejection"] = mean(no, "refused")[0]
            item["partial_rate"] = mean(done, "partial")[0]
            item["cost_usd_per_q"] = mean(done, "cost_usd")[0]
            times = [r["wall_seconds"] for r in done if r.get("wall_seconds") is not None]
            item["p95_seconds"] = round(float(np.percentile(times, 95)), 3) if times else None
            item["sources_mismatch"] = sum(r.get("sources_match") == 0 for r in done)
            item["unlocated_chunks"] = sum(r.get("post_unlocated", 0) for r in done)
            summary.append(item)
        family = []
        for a, b, metric in MAIN_TESTS:
            pick = lambda c: {r["qid"]: r[metric] for r in mine  # noqa: E731
                              if r["config"] == c and not r["error"] and r.get(metric) is not None}
            left, right = pick(a), pick(b)
            qids = sorted(left.keys() & right.keys())
            if qids:
                family.append({"dataset": ds, "test": f"{a}-{b}", "metric": metric} | rag_stats.paired(
                    [left[q] for q in qids], [right[q] for q in qids]))
        for t, p in zip(family, rag_stats.holm([t["p"] for t in family])):
            t["p_holm"] = p
        tests += family
    return summary, tests


COLUMNS = [("Context Recall", "ctx_recall", "%"), ("Context Precision", "ctx_precision", "%"), ("F1", "f1", "x"),
           ("Answer Recall", "answer_recall", "%"), ("Faithfulness (n)", None, ""), ("False Refusal", "false_refusal", "%"),
           ("Negative Rejection", "negative_rejection", "%"), ("p95 (s)", "p95_seconds", "s"),
           ("USD/câu", "cost_usd_per_q", "$")]


def markdown(summary: list[dict], mode: str) -> str:
    fmt = {"%": lambda v: f"{v:.1%}", "x": lambda v: f"{v:.3f}", "s": lambda v: f"{v:.2f}", "$": lambda v: f"{v:.6f}"}
    lines = []
    if mode == "mock":
        lines += ["> **BACKEND GIẢ - chỉ kiểm runner, không phải kết quả.**", ""]
    for ds in dict.fromkeys(s["dataset"] for s in summary):
        lines += [f"## {ds}", "", "| Cấu hình | " + " | ".join(c[0] for c in COLUMNS) + " | Lỗi |",
                  "|" + "---|" * (len(COLUMNS) + 2)]
        by = {s["config"]: s for s in summary if s["dataset"] == ds}
        for code in CONFIGS:
            s = by.get(code)
            cells = ["chưa đo" if not s or not key or s[key] is None else fmt[kind](s[key])
                     for _, key, kind in COLUMNS]
            lines.append(f"| {code} | " + " | ".join(cells) + f" | {s['errors'] if s else '-'} |")
        lines += ["", "- Context Recall/Precision tính trên đoạn thực sự vào prompt (sau cổng). USD/câu là "
                  "usage_logs của câu trả lời, chưa gồm embedding, gợi ý khi từ chối và rewrite.", ""]
    return "\n".join(lines) + "\n"


def write_outputs(out: pathlib.Path, mode: str, info: dict) -> None:
    with (out / "raw.jsonl").open(encoding="utf-8") as fh:
        rows = [process(json.loads(line)) for line in fh]
    if not rows:
        return
    summary, tests = summarise(rows)
    secondary = rag_secondary.summarise(rows)
    for name, data in (("per_question.csv", rows), ("summary.csv", summary), ("tests.csv", tests),
                       ("secondary.csv", secondary)):
        if data:
            e.write_csv(out / name, data)
    text = markdown(summary, mode) + (rag_secondary.markdown(secondary) if secondary else "")
    (out / "tables.md").write_text(text, encoding="utf-8")
    (out / "run_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")


def count(manifest: dict, datasets: list[str], codes: list[str], max_q: int | None) -> dict:
    out = {"chat_calls": 0, "retrieval_tests_min": 0, "retrieval_tests": 0, "skipped": [], "too_long_questions": 0}
    for ds in datasets:
        spec = manifest["datasets"][ds]
        questions = load_dataset(spec)["questions"][:max_q]
        long_q = sum(len(q["question"]) > MAX_QUESTION_CHARS for q in questions)
        out["too_long_questions"] += long_q
        for code in codes:
            if rag_config_for(manifest, ds, code) is None or code not in spec["agents"]:
                out["skipped"].append(f"{ds}:{code}")
                continue
            out["chat_calls"] += len(questions) - long_q
            out["retrieval_tests_min"] += len(questions) - long_q
            out["retrieval_tests"] += 2 * (len(questions) - long_q)
    out["max_usd"] = round(out["chat_calls"] * CHAT_CEILING_USD, 4)
    out["embedding_calls_max"] = out["retrieval_tests"] + out["chat_calls"]    # mỗi lần thử và mỗi chat embed lại
    out["suggestion_calls_max"] = out["chat_calls"]    # một lời gọi gợi ý khi từ chối, đã gộp trong max_usd
    out["note"] = "max_usd là trần; chi phí thật đo sau 5 câu mỗi bộ. Chưa gồm embedding lúc nạp kho."
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["count", "offline", "mock", "real"], required=True)
    ap.add_argument("--manifest")
    ap.add_argument("--datasets", nargs="+")
    ap.add_argument("--configs", nargs="+", choices=list(CONFIGS), default=list(CONFIGS))
    ap.add_argument("--max-q", type=int)
    ap.add_argument("--question-mode", choices=["original", "title+question"],
                    help="ghi đè question_mode của Qasper (chẩn đoán trên dev)")
    ap.add_argument("--max-calls", type=int)
    ap.add_argument("--max-usd", type=float)
    ap.add_argument("--confirm-cost", action="store_true", help="đã được Hùng duyệt chi phí (D1)")
    ap.add_argument("--retry-errors", action="store_true", help="gửi lại các câu đã lỗi (có thể tốn thêm tiền)")
    ap.add_argument("--usage-db", help="tên container postgres để đọc token và chi phí, vd. conduit-postgres")
    ap.add_argument("--store", default=str(e.HERE / "cache" / "product-eval.sqlite"))
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    if args.mode == "offline":
        if not args.out:
            ap.error("--mode offline cần --out của lần chạy trước")
        out = pathlib.Path(args.out)
        info_file = out / "run_info.json"
        info = json.loads(info_file.read_text(encoding="utf-8")) if info_file.exists() else {}
        write_outputs(out, info.get("mode", "offline"), info)
        print("->", out)
        return
    if not args.manifest:
        ap.error("cần --manifest")
    manifest = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))
    datasets = args.datasets or list(manifest["datasets"])
    if args.question_mode and "qasper" in manifest["datasets"]:
        manifest["datasets"]["qasper"]["question_mode"] = args.question_mode
    if args.mode == "count":
        print(json.dumps(count(manifest, datasets, args.configs, args.max_q), ensure_ascii=False, indent=1))
        return
    if args.mode == "real":
        if not args.confirm_cost or args.max_calls is None or args.max_usd is None:
            ap.error("--mode real cần --confirm-cost, --max-calls và --max-usd")
        backend = HttpBackend(manifest.get("api", DEFAULT_API), args.usage_db)
        store = Store(args.store)
    else:
        backend = MockBackend(manifest, {ds: load_dataset(manifest["datasets"][ds]) for ds in datasets})
        store = Store(":memory:")
    guard = Guard(args.max_calls or 10 ** 9, args.max_usd or float("inf"))
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = pathlib.Path(args.out) if args.out else e.HERE / "results" / f"rag-product-{args.mode}-{stamp}"
    if (out / "raw.jsonl").exists() and args.mode == "real":
        out = out.with_name(out.name + "-" + stamp)     # không ghi đè kết quả cũ; câu đã hỏi vẫn lấy từ store
    out.mkdir(parents=True, exist_ok=True)
    stopped = run(manifest, datasets, args.configs, backend, store, guard, out / "raw.jsonl", args.retry_errors,
                  args.max_q)
    info = {"mode": args.mode, "timestamp": stamp, "manifest": manifest, "datasets": datasets, "configs": args.configs,
            "code_version": code_version(), "chat_calls": guard.calls, "usd_estimate": round(guard.usd, 4),
            "stopped": stopped}
    write_outputs(out, args.mode, info)
    print(json.dumps({"chat_calls": guard.calls, "stopped": stopped}, ensure_ascii=False), "->", out)


if __name__ == "__main__":
    main()
