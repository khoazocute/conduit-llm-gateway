"""K3: nạp kho K1 (Qasper, ConditionalQA, MLQA) vào backend THẬT, mỗi (bộ, chỉ mục) một agent, rồi ghi manifest cho
runner của Hùng (eval_rag_product.py).

Chỉ mục (kho) và mã cấu hình dùng chung kho (đổi cấu hình truy hồi không cần nạp lại):
  r0    fixed-1000                                    -> R0
  plain structure-500 (overlap 0, min_size 200)       -> R1 (vector), R2 (vector + BM25)
  meta  như plain + metadata_prefix                   -> R3 (vector), R4 (vector + BM25 trên tiền tố)

Chế độ:
  count (mặc định)  KHÔNG mạng: đếm tệp, đoạn, token embedding và USD (tiktoken cl100k_base).
  real              gọi backend thật. Bắt buộc --confirm-cost và --max-usd (chỉ sau khi Hùng duyệt, D1).

Tài khoản creator: RAG_EVAL_CREATOR_EMAIL / RAG_EVAL_CREATOR_PASSWORD (giống runner). Không ghi mật khẩu ra file.
Chạy lại được: tệp đã ready bỏ qua, tệp failed xóa rồi nạp lại (tối đa --retries lần), agent tìm lại theo tên.
Hàng đợi nạp của backend nhỏ (2 luồng, 20 chỗ, đầy thì tệp failed ngay, không tốn phí): giữ tối đa --in-flight tệp
đang processing.

  python k3_index.py                                   # đếm
  python k3_index.py --mode real --confirm-cost --max-usd 0.20 --out product-manifest.json
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request
import uuid

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE / "data" / "prepared-k1"
AI_SERVICE = HERE.parents[1] / "ai-service"
DATASETS = ("qasper", "conditionalqa", "mlqa")
PRICE_PER_TOKEN = 0.02 / 1_000_000          # text-embedding-3-small
STRUCTURE = {"chunk_size": 500, "overlap": 0, "min_size": 200}
INDEXES = {
    "r0": {"method": "fixed", "params": {"chunk_size": 1000, "overlap": 0}, "codes": ("R0",)},
    "plain": {"method": "structure", "params": dict(STRUCTURE), "codes": ("R1", "R2")},
    "meta": {"method": "structure", "params": {**STRUCTURE, "metadata_prefix": True}, "codes": ("R3", "R4")},
}
CONTEXT_CHARS, THRESHOLD = 5000, 0.67
QUESTION_MODE = {"qasper": "title+question"}


class Stop(Exception):
    pass


# ---- cấu hình ------------------------------------------------------------------------------------------------------

def rag_config(index: str, bm25: bool = False, bm25_metadata: bool = False) -> dict:
    """Cấu hình đầy đủ (cùng pipeline với eval_rag_product.default_rag_config), chunking theo chỉ mục."""
    spec = INDEXES[index]
    retrieve = {"context_chars": CONTEXT_CHARS}
    if bm25:
        retrieve["bm25"] = True
    if bm25_metadata:
        retrieve["bm25_metadata"] = True
    return {"kb_type": "vector", "chunking": {"method": spec["method"], "params": dict(spec["params"])}, "top_k": 5,
            "pipeline": [
                {"step": "detect_language", "enabled": False},
                {"step": "rewrite_query", "enabled": False},
                {"step": "recall_memory", "enabled": False},
                {"step": "retrieve", "enabled": True, "params": retrieve},
                {"step": "filter_relevance", "enabled": True,
                 "params": {"max_distance": THRESHOLD, "gate_only": True}},
                {"step": "build_context", "enabled": True},
                {"step": "web_search", "enabled": True},
                {"step": "call_llm", "enabled": True}]}


def code_configs() -> dict:
    """rag_config của manifest. R3/R4 có metadata_prefix trong chunking.params nên check_knowledge_base của runner
    từ chối chạy R3/R4 trên kho không có tiền tố (runner so params của cấu hình với chunking_used)."""
    return {
        "R0": rag_config("r0"),
        "R1": rag_config("plain"),
        "R2": rag_config("plain", bm25=True),
        "R3": rag_config("meta"),
        "R4": rag_config("meta", bm25=True, bm25_metadata=True),
    }


def agent_title(dataset: str, index: str) -> str:
    return f"K3 eval {dataset} {index}"


def manifest(api: str, agents: dict, files: dict, indexes: list[str], split: str) -> dict:
    """agents: {(bộ, chỉ mục): uuid}; files: {bộ: {tên tệp: doc_id}}."""
    out = {"api": api, "model": "gpt-4o-mini", "datasets": {}, "rag_config": {}}
    configs = code_configs()
    for dataset in sorted({d for d, _ in agents}):
        entry = {"data": [f"data/prepared-k1/{dataset}/{split}"], "files": files[dataset], "agents": {}}
        if dataset in QUESTION_MODE:
            entry["question_mode"] = QUESTION_MODE[dataset]
        for index in indexes:
            if (dataset, index) in agents:
                for code in INDEXES[index]["codes"]:
                    entry["agents"][code] = agents[(dataset, index)]
        out["datasets"][dataset] = entry
    for index in indexes:
        for code in INDEXES[index]["codes"]:
            out["rag_config"][code] = configs[code]
    return out


# ---- đếm (không mạng) ----------------------------------------------------------------------------------------------

def load_files(dataset: str) -> dict:
    files = json.loads((DATA / dataset / "files.json").read_text(encoding="utf-8"))
    missing = [f for f in files if not (DATA / dataset / "upload" / f).exists()]
    if missing:
        raise Stop(f"{dataset}: thiếu {len(missing)} tệp trong upload/ (chạy lại prepare_k1.py)")
    return files


def count(datasets: list[str], indexes: list[str]) -> dict:
    sys.path.insert(0, str(AI_SERVICE))
    import tiktoken  # noqa: PLC0415 - chỉ cần khi đếm
    from chunk_context import chunk_prefix, document_title, index_text  # noqa: PLC0415
    from chunking import chunk, normalize  # noqa: PLC0415

    enc = tiktoken.get_encoding("cl100k_base")
    rows, total = [], 0
    for dataset in datasets:
        files = load_files(dataset)
        for index in indexes:
            spec = INDEXES[index]
            params = {("size" if k == "chunk_size" else k): v for k, v in spec["params"].items()
                      if k != "metadata_prefix"}
            prefix = spec["params"].get("metadata_prefix", False)
            chunks = tokens = 0
            for name in files:
                text = (DATA / dataset / "upload" / name).read_text(encoding="utf-8")
                title = document_title(name, normalize(text))
                for c in chunk(text, spec["method"], params):
                    body = index_text(chunk_prefix(title, c.metadata.get("heading_path")), c.text) if prefix else c.text
                    tokens += len(enc.encode(body))
                    chunks += 1
            usd = tokens * PRICE_PER_TOKEN
            total += tokens
            rows.append({"dataset": dataset, "index": index, "files": len(files), "chunks": chunks,
                         "tokens": tokens, "usd": round(usd, 4)})
    return {"rows": rows, "tokens": total, "usd": round(total * PRICE_PER_TOKEN, 4),
            "uploads": sum(r["files"] for r in rows)}


# ---- backend thật --------------------------------------------------------------------------------------------------

class Backend:
    def __init__(self, api: str):
        self.api = api.rstrip("/")
        email = os.environ.get("RAG_EVAL_CREATOR_EMAIL")
        password = os.environ.get("RAG_EVAL_CREATOR_PASSWORD")
        if not email or not password:
            raise Stop("Thiếu RAG_EVAL_CREATOR_EMAIL / RAG_EVAL_CREATOR_PASSWORD")
        self._credentials = {"email": email, "password": password}
        self._token, self._token_at = None, 0.0

    def _auth(self) -> str:
        if not self._token or time.time() - self._token_at > 600:   # access token sống 20 phút
            body = self._request("POST", "/auth/login", json.dumps(self._credentials).encode(),
                                 "application/json", token=None)
            self._token, self._token_at = json.loads(body)["access_token"], time.time()
        return self._token

    def _request(self, method, path, data=None, content_type=None, token="auto", timeout=120) -> bytes:
        headers = {}
        if content_type:
            headers["Content-Type"] = content_type
        if token == "auto":
            token = self._auth()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(self.api + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            raise Stop(f"{method} {path}: HTTP {exc.code} {exc.read()[:300]!r}") from exc

    def json(self, method, path, payload=None):
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        body = self._request(method, path, data, "application/json; charset=utf-8" if data else None)
        return json.loads(body) if body else None

    def my_agents(self) -> list[dict]:
        out, page = [], 0
        while True:
            got = self.json("GET", f"/agents/mine?page={page}&size=100")
            out += got["items"]
            if len(got["items"]) < 100:
                return out
            page += 1

    def upload(self, agent_id: str, path: pathlib.Path) -> dict:
        boundary = uuid.uuid4().hex
        # Tên tệp UTF-8 nguyên dạng (MLQA có tên tiếng Việt); backend giữ tên gốc trong file_name.
        head = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
                f"Content-Type: text/plain; charset=utf-8\r\n\r\n").encode("utf-8")
        data = head + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        body = self._request("POST", f"/agents/{agent_id}/knowledge-base", data,
                             f"multipart/form-data; boundary={boundary}")
        return json.loads(body)


def ensure_agent(backend: Backend, existing: dict, dataset: str, index: str) -> str:
    title = agent_title(dataset, index)
    if title in existing:
        agent_id = existing[title]
    else:
        agent_id = backend.json("POST", "/agents", {
            "title": title, "introduction": "K3 evaluation knowledge base (do not use)",
            "price_vnd": 0, "default_credit_granted": 0})["id"]
        existing[title] = agent_id
    # chunking_used chốt lúc tải lên -> đặt cấu hình TRƯỚC khi nạp.
    backend.json("PUT", f"/agents/{agent_id}/rag-config", rag_config(index))
    return agent_id


def index_files(backend: Backend, agent_id: str, dataset: str, index: str, files: dict,
                in_flight: int, retries: int, poll: float) -> None:
    folder = DATA / dataset / "upload"
    want = INDEXES[index]
    attempts = {name: 0 for name in files}
    while True:
        kb = backend.json("GET", f"/agents/{agent_id}/knowledge-base")
        by_name = {item["file_name"]: item for item in kb}
        stray = [n for n in by_name if n not in files]
        if stray:
            raise Stop(f"{dataset}/{index}: kho có tệp ngoài danh sách {stray[:3]}; xóa tay rồi chạy lại")
        for name, item in by_name.items():
            used = item.get("chunking_used") or {}
            params = used.get("params") or {}
            if item["status"] == "ready" and (used.get("requested_method") != want["method"]
                                              or any(params.get(k) != v for k, v in want["params"].items())):
                raise Stop(f"{dataset}/{index}: {name} nạp bằng {used}, cần {want}; xóa tay rồi chạy lại")
        failed = [n for n, i in by_name.items() if i["status"] == "failed"]
        for name in failed:
            if attempts[name] > retries:
                raise Stop(f"{dataset}/{index}: {name} lỗi {attempts[name]} lần, dừng (xem log backend)")
            backend.json("DELETE", f"/agents/{agent_id}/knowledge-base/{by_name[name]['id']}")
            del by_name[name]
        ready = sum(1 for i in by_name.values() if i["status"] == "ready")
        processing = sum(1 for i in by_name.values() if i["status"] == "processing")
        todo = [n for n in files if n not in by_name]
        print(f"  {dataset}/{index}: ready {ready}/{len(files)}, processing {processing}, chờ tải {len(todo)}",
              flush=True)
        if ready == len(files):
            return
        for name in todo[: max(0, in_flight - processing)]:
            attempts[name] += 1
            backend.upload(agent_id, folder / name)
        time.sleep(poll)


def run_real(args, datasets, indexes) -> dict:
    estimate = count(datasets, indexes)
    if estimate["usd"] > args.max_usd:
        raise Stop(f"Ước {estimate['usd']} USD > --max-usd {args.max_usd}")
    backend = Backend(args.api)
    existing = {a["title"]: a["id"] for a in backend.my_agents()}
    agents, files = {}, {}
    for dataset in datasets:
        files[dataset] = load_files(dataset)
        for index in indexes:
            agent_id = ensure_agent(backend, existing, dataset, index)
            agents[(dataset, index)] = agent_id
            print(f"{dataset}/{index}: agent {agent_id}", flush=True)
            index_files(backend, agent_id, dataset, index, files[dataset], args.in_flight, args.retries, args.poll)
    return manifest(args.api, agents, files, indexes, args.split)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=("count", "real"), default="count")
    ap.add_argument("--datasets", nargs="+", choices=DATASETS, default=list(DATASETS))
    ap.add_argument("--indexes", nargs="+", choices=tuple(INDEXES), default=["plain", "meta"])
    ap.add_argument("--api", default="http://localhost:8081/api")
    ap.add_argument("--split", choices=("dev", "test"), default="dev", help="bộ câu hỏi ghi vào manifest")
    ap.add_argument("--out", default=str(HERE / "product-manifest.json"))
    ap.add_argument("--confirm-cost", action="store_true")
    ap.add_argument("--max-usd", type=float)
    ap.add_argument("--in-flight", type=int, default=4)
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--poll", type=float, default=3.0)
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        if args.mode == "count":
            result = count(args.datasets, args.indexes)
            for r in result["rows"]:
                print(f"{r['dataset']:14s} {r['index']:6s} files={r['files']:4d} chunks={r['chunks']:6d} "
                      f"tokens={r['tokens']:10,d} usd={r['usd']:.4f}")
            print(f"TOTAL uploads={result['uploads']} tokens={result['tokens']:,} usd={result['usd']:.4f}")
            return
        if not args.confirm_cost or args.max_usd is None:
            raise Stop("mode real cần --confirm-cost và --max-usd (sau khi Hùng duyệt)")
        out = run_real(args, args.datasets, args.indexes)
        pathlib.Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Đã ghi manifest: {args.out}")
    except Stop as exc:
        sys.exit(f"DỪNG: {exc}")


if __name__ == "__main__":
    main()
