"""Kiểm tra trước khi chạy H3 thật. KHÔNG gọi gì có thể tốn tiền.

Không có --live: chỉ đọc file (manifest, dữ liệu, cấu hình LiteLLM).
Có --live: thêm đăng nhập và các GET. KHÔNG gọi retrieval-test (embed câu hỏi), KHÔNG gửi chat, KHÔNG gọi /health của
LiteLLM (đường đó gọi thử nhà cung cấp).

Chạy: python h3_preflight.py --manifest product-manifest.json [--live] [--configs R0 R1]
Mã thoát 1 nếu có mục TRƯỢT. Mục TAY phải kiểm bằng mắt, script không chứng minh được.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import urllib.parse
import urllib.request

import eval_rag_product as p

LITELLM_CONFIG = p.e.HERE.parents[1] / "proxy-configs/litellm/config.yaml"
CREDIT_PER_QUESTION = 7000    # ước lượng dư: ~4.100 token x 1,5; đối chiếu lại sau 5 câu đầu
OK, FAIL, MANUAL = "ĐẠT", "TRƯỢT", "TAY"


def static_checks(manifest: dict, datasets: list[str], codes: list[str], litellm_text: str) -> list[tuple]:
    out = []
    api = urllib.parse.urlparse(manifest.get("api", p.DEFAULT_API))
    out.append((OK if api.path.rstrip("/") == "/api" else FAIL, "URL backend", f"{api.geturl()} (cần context-path /api)"))
    out.append((OK if manifest.get("model", "gpt-4o-mini") == "gpt-4o-mini" else FAIL, "Model khai trong manifest",
                manifest.get("model", "gpt-4o-mini")))
    for ds in datasets:
        spec = manifest["datasets"][ds]
        try:
            data = p.load_dataset(spec)
        except (p.Stop, OSError, KeyError, ValueError) as exc:
            out.append((FAIL, f"Dữ liệu {ds}", str(exc)))
            continue
        qs = data["questions"]
        long_q = sum(len(q["question"]) > p.MAX_QUESTION_CHARS for q in qs)
        out.append((OK, f"Dữ liệu {ds}", f"{len(data['docs'])} tài liệu, {len(qs)} câu "
                    f"({sum(q['answerable'] for q in qs)} có đáp án), question_mode={spec.get('question_mode', 'original')}"))
        if ds == "qasper" and spec.get("question_mode") != "title+question":
            out.append((FAIL, "Giao thức Qasper", "bảng chính phải dùng question_mode=title+question"))
        out.append((OK if not long_q else FAIL, f"Câu dài quá {p.MAX_QUESTION_CHARS} ký tự ({ds})", str(long_q)))
        for code in codes:
            try:
                config = p.rag_config_for(manifest, ds, code)
                if config is None:
                    out.append((MANUAL, f"{ds} {code}", "chưa chạy được: " + p.PENDING_NOTE))
                    continue
                p.check_config(config)
            except p.Stop as exc:
                out.append((FAIL, f"{ds} {code}", str(exc)))
                continue
            agent = spec.get("agents", {}).get(code, "")
            valid = bool(re.fullmatch(r"[0-9a-fA-F-]{36}", agent))
            out.append((OK if valid else FAIL, f"{ds} {code}: agent", agent or "chưa khai"))
    block = re.findall(r"fallbacks:\s*\n((?:\s+-.*\n?)+)", litellm_text)
    targets = re.findall(r"-\s*([\w.-]+)\s*:", "".join(block))
    out.append((OK if "model_name: gpt-4o-mini" in litellm_text else FAIL, "LiteLLM có alias gpt-4o-mini", ""))
    out.append((FAIL if "gpt-4o-mini" in targets else OK, "Fallback của gpt-4o-mini",
                f"fallbacks chỉ khai cho: {', '.join(targets) or 'không có'}"))
    out.append((MANUAL, "Retry ẩn của LiteLLM", "retry_policy vẫn thử lại lỗi tạm thời (timeout/429/5xx) và backend không "
                "đọc header retry; sau mỗi đợt xem `docker logs conduit-litellm` và đối chiếu số lượt ở nhà cung cấp"))
    out.append((MANUAL, "Biến môi trường của backend", "chạy backend với CHAT_DEFAULT_MODEL=gpt-4o-mini, "
                "LITELLM_MASTER_KEY đúng, KHÔNG đặt RAG_HARDENED_CONTEXT=false; chỉ xác nhận được model sau lượt chat đầu "
                "(runner tự dừng nếu khác)"))
    return out


def get_json(url: str, token: str | None = None):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"} if token else {})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read())


def live_checks(manifest: dict, datasets: list[str], codes: list[str], backend, fetch=get_json) -> list[tuple]:
    out = []

    def check(name, fn):
        try:
            ok, detail = fn()
            out.append((OK if ok else FAIL, name, detail))
        except Exception as exc:  # noqa: BLE001  mọi lỗi của một mục là TRƯỢT mục đó, vẫn kiểm mục sau
            out.append((FAIL, name, f"{type(exc).__name__}: {exc}"[:200]))

    ai = os.environ.get("AI_SERVICE_BASE_URL", "http://localhost:8000")
    proxy = os.environ.get("LITELLM_BASE_URL", "http://localhost:4000/v1").removesuffix("/v1")
    check("ai-service /health", lambda: (fetch(ai + "/health").get("status") == "ok", ai))
    check("LiteLLM /health/liveliness", lambda: (bool(fetch(proxy + "/health/liveliness")), proxy))

    def get(role, path):
        return json.loads(backend._call(role, "GET", path))

    check("Tài khoản creator đăng nhập", lambda: ("items" in get("CREATOR", "/agents/mine?size=1"), "GET /agents/mine"))
    owned: set = set()

    def purchases():
        page = 0
        while True:
            body = get("BUYER", f"/purchases?page={page}&size=100")
            owned.update(item["agent"]["id"] for item in body["items"])
            if len(body["items"]) < 100:
                return True, f"buyer sở hữu {len(owned)} agent"
            page += 1

    check("Tài khoản buyer đăng nhập và thư viện", purchases)
    need = 0
    for ds in datasets:
        spec = manifest["datasets"][ds]
        data = p.load_dataset(spec)
        for code in codes:
            config, agent = p.rag_config_for(manifest, ds, code), spec.get("agents", {}).get(code)
            if config is None or not agent:
                continue
            need += len(data["questions"]) * CREDIT_PER_QUESTION
            check(f"{ds} {code}: agent published", lambda a=agent: (
                (status := get("CREATOR", f"/agents/{a}")["status"]) == "published", status))
            check(f"{ds} {code}: buyer đã mua", lambda a=agent: (a in owned, a))
            check(f"{ds} {code}: kho ready, đúng tài liệu và chunking", lambda a=agent, s=spec, d=data, c=config: (
                True, f"{len(p.check_knowledge_base(backend.knowledge_base(a), s, d['docs'], c)[0])} tài liệu"))
            check(f"{ds} {code}: đọc được rag-config hiện tại", lambda a=agent: (
                True, json.dumps(backend.get_config(a), ensure_ascii=False)[:120]))
    check("Credit của buyer", lambda: (
        (balance := get("BUYER", "/wallet")["balance"]) >= need, f"{balance} credit, ước cần {need}"))
    out.append((MANUAL, "Pipeline thực tế", "runner ghi effective_config từng câu; sau chạy thử 5 câu đối chiếu "
                "sources_match và log 'RAG retrieval' của backend"))
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--datasets", nargs="+")
    ap.add_argument("--configs", nargs="+", choices=list(p.CONFIGS), default=list(p.CONFIGS))
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    manifest = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))
    datasets = args.datasets or list(manifest["datasets"])
    results = static_checks(manifest, datasets, args.configs, LITELLM_CONFIG.read_text(encoding="utf-8"))
    if args.live:
        backend = p.HttpBackend(manifest.get("api", p.DEFAULT_API))
        results += live_checks(manifest, datasets, args.configs, backend)
    for status, name, detail in results:
        print(f"[{status:5}] {name}: {detail}")
    failed = sum(s == FAIL for s, _, _ in results)
    print(f"\n{failed} mục trượt" + ("" if args.live else " (chưa kiểm phần --live)"))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
