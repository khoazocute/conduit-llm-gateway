"""Fault matrix cho LiteLLM (TF-9, bao cao phan bien 24/11): 429, 500, 503, timeout.

Khac fault_injection.sh (key OpenAI sai -> 401), day dung NHA CUNG CAP OPENAI GIA tra loi tam thoi:
  - Chay 1 container LiteLLM PHU (cong 4001) voi ban sao config.yaml, moi deployment openai/*
    tro api_base ve may chu gia tren host (cong 18999). LiteLLM chinh (cong 4000) khong bi dung.
  - 5 item GSM8K da khoa trong D15 x 4 loi, goi thang conduit-pool; fallbacks sang claude-haiku
    (THAT, co phi) khi loi. Do: ty le phuc hoi, thoi gian, so lan thu o upstream gia, model tra loi.
Khong qua app Conduit nen KHONG do credit/ledger (ghi vao gioi han).
Chay: python experiments/scripts/fault_matrix.py     (can docker, .env co ANTHROPIC_API_KEY + LITELLM_MASTER_KEY)
"""
from __future__ import annotations

import json
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
IDS = ["gsm8k_01", "gsm8k_03", "gsm8k_06", "gsm8k_08", "gsm8k_12"]
MODES = ["429", "500", "503", "timeout"]
FAKE_PORT, LL_PORT, CNAME = 18999, 4001, "conduit-litellm-fault"
STATE = {"mode": "429", "count": 0}
LOCK = threading.Lock()


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):  # im lang
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(n)
        with LOCK:
            STATE["count"] += 1
            mode = STATE["mode"]
        if mode == "timeout":
            time.sleep(120)  # > timeout 45 s cua LiteLLM
            return
        code = int(mode)
        body = json.dumps({"error": {"message": f"fault matrix {code}", "type": "fault",
                                      "code": str(code)}}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def load_env():
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def main():
    env = load_env()
    out_dir = ROOT / "experiments/results" / f"fault-matrix-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True)
    cfg = (ROOT / "proxy-configs/litellm/config.yaml").read_text(encoding="utf-8")
    cfg = cfg.replace("      api_key: os.environ/OPENAI_API_KEY",
                      "      api_key: os.environ/OPENAI_API_KEY\n"
                      f"      api_base: http://host.docker.internal:{FAKE_PORT}/v1")
    cfg_path = out_dir / "config.fault.yaml"
    cfg_path.write_text(cfg, encoding="utf-8")

    srv = ThreadingHTTPServer(("0.0.0.0", FAKE_PORT), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    subprocess.run(["docker", "rm", "-f", CNAME], capture_output=True)
    subprocess.run(["docker", "run", "-d", "--name", CNAME, "--env-file", str(ROOT / ".env"),
                    "-p", f"{LL_PORT}:4000", "-v", f"{cfg_path}:/app/config.yaml:ro",
                    "ghcr.io/berriai/litellm:v1.83.14-stable",
                    "--config", "/app/config.yaml", "--port", "4000"], check=True)
    try:
        for _ in range(60):
            try:
                if requests.get(f"http://localhost:{LL_PORT}/health/liveliness", timeout=3).ok:
                    break
            except requests.RequestException:
                pass
            time.sleep(3)
        prompts = {it["id"]: it["prompt"] for it in
                   json.loads((ROOT / "experiments/prompts/prompts.json").read_text(encoding="utf-8"))["gsm8k"]}
        rows = []
        for mode in MODES:
            for pid in IDS:
                with LOCK:
                    STATE["mode"], STATE["count"] = mode, 0
                t = time.perf_counter()
                row = {"mode": mode, "item": pid}
                try:
                    r = requests.post(
                        f"http://localhost:{LL_PORT}/v1/chat/completions",
                        headers={"Authorization": f"Bearer {env['LITELLM_MASTER_KEY']}"},
                        json={"model": "conduit-pool", "temperature": 0, "max_tokens": 1024,
                              "messages": [{"role": "user", "content": prompts[pid]}]}, timeout=400)
                    row["http"] = r.status_code
                    row["model_group"] = r.headers.get("x-litellm-model-group")
                    j = r.json()
                    row["model"] = j.get("model")
                    row["answered"] = bool(r.ok and j["choices"][0]["message"]["content"])
                    row["usage"] = j.get("usage")
                except Exception as e:  # noqa: BLE001
                    row.update(http=None, answered=False, error=str(e)[:200])
                row["elapsed_s"] = round(time.perf_counter() - t, 2)
                with LOCK:
                    row["upstream_attempts"] = STATE["count"]
                rows.append(row)
                print(row, flush=True)
        (out_dir / "results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
        print("saved", out_dir / "results.json")
    finally:
        subprocess.run(["docker", "rm", "-f", CNAME], capture_output=True)
        srv.shutdown()


if __name__ == "__main__":
    main()
