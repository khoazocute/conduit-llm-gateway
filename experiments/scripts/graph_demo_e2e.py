"""TASK-78/80: chay thu graph RAG tu dau den cuoi tren he thong that (co phi, toi da ~70 luot, D1).

  1. Tao creator/admin/buyer moi + agent mien phi, duyet, mua (qua API that).
  2. PUT rag-config {graph, structure, top_k 4}; nap tai lieu demo (tu soan, tieng Viet khong dau) qua ai-service
     /graph/ingest (gpt-4o-mini trich thuc the/quan he) -> Neo4j.
  3. Chat 4 cau (3 co trong tai lieu, 1 khong co) qua SSE; in cau tra loi, credit, nguon truy hoi.
  4. Cach ly: agent B (graph, khong tai lieu) hoi cung cau -> ai-service tra rong; agent A tra doan.
  5. Tat call_llm -> chat chi tra nguon, credit 0, KHONG goi LLM (mien phi).

Can: docker compose (postgres, redis, litellm, neo4j, seaweedfs), ai-service tren :8000, backend tren :8081.
Chay: python experiments/scripts/graph_demo_e2e.py
"""
from __future__ import annotations

import io
import json
import os
import sys
import time
import uuid
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
import run_experiment as rx  # noqa: E402

AI = os.getenv("AI_SERVICE_URL", "http://localhost:8000")
TOKEN = os.getenv("AI_SERVICE_TOKEN", "dev-only-ai-service-token")

DOC = """# Chuong trinh Ky su AI - Hoc vien Aurora

## 1. Gioi thieu
Chuong trinh Ky su AI do Khoa Khoa hoc May tinh cua Hoc vien Aurora phu trach. Truong khoa la TS. Le Van An.
Chuong trinh dao tao trong 4 nam, moi nam hai hoc ky.

## 2. Hoc phi
Hoc phi chuong trinh Ky su AI la 15 trieu dong moi hoc ky. Sinh vien dong hoc phi truoc ngay 10 cua thang dau
hoc ky. Hoc phi khong bao gom giao trinh va phi thi lai.

## 3. Hoc bong
Hoc bong Aurora danh cho sinh vien chuong trinh Ky su AI co diem trung binh tu 8.5 tro len, gia tri bang 50 phan
tram hoc phi. Hoi dong hoc bong do PGS. Tran Thi Binh dung dau. Don xet hoc bong nop cho Phong Cong tac Sinh vien
truoc ngay 5 thang dau hoc ky.

## 4. Phong thi nghiem
Phong thi nghiem Robot nam o toa nha B, tang 3, do Khoa Khoa hoc May tinh quan ly. Sinh vien duoc muon thiet bi
sau khi hoan thanh khoa an toan do giang vien Pham Quoc Cuong to chuc.
"""

QUESTIONS = [
    ("Ai la truong khoa phu trach chuong trinh Ky su AI?", True),
    ("Hoc bong Aurora yeu cau diem trung binh toi thieu bao nhieu?", True),
    ("Ai to chuc khoa an toan truoc khi muon thiet bi o phong Robot?", True),
    ("Gio mo cua thu vien la may gio?", False),
]


def main() -> None:
    run_id = uuid.uuid4().hex[:8]
    _, creator = rx.register_and_login(f"graph.creator.{run_id}@conduit.dev", role="creator")
    _, admin = rx.register_and_login(f"graph.admin.{run_id}@conduit.dev", role="admin")
    _, buyer = rx.register_and_login(f"graph.buyer.{run_id}@conduit.dev")

    def make_agent(title: str) -> str:
        r = rx._req("POST", "/agents", token=creator, json_body={
            "title": title, "introduction": "Agent demo graph RAG", "price_vnd": 0,
            "default_credit_granted": 200000})
        r.raise_for_status()
        aid = r.json()["id"]
        rx._req("POST", f"/agents/{aid}/submit", token=creator, json_body={}).raise_for_status()
        rx._req("POST", f"/admin/agents/{aid}/approve", token=admin, json_body={}).raise_for_status()
        rx._req("POST", f"/agents/{aid}/purchases", token=buyer, json_body={"payment_method": "mock"}).raise_for_status()
        return aid

    agent_a, agent_b = make_agent(f"Graph A {run_id}"), make_agent(f"Graph B {run_id}")
    cfg = {"kb_type": "graph", "chunking": {"method": "structure", "params": {"chunk_size": 600, "min_size": 100}},
           "top_k": 4}
    for aid in (agent_a, agent_b):
        r = rx._req("PUT", f"/agents/{aid}/rag-config", token=creator, json_body=cfg)
        assert r.status_code == 200, r.text
    print(f"agents: A={agent_a} B={agent_b}")

    # --- nap tai lieu cho A ---
    # SeaweedFS 4.51 khong chay duoc tren may nay (exec format error) nen KHONG qua upload cua backend; goi
    # thang ai-service /graph/ingest voi dung tham so ma KnowledgeBaseIngestionService se gui (agent_id do
    # ben goi dat, chunking theo rag_config, ten tham so da doi: chunk_size -> size). Nhanh upload -> ingest
    # duoc kiem bang test don vi (KnowledgeBaseIngestionServiceTest).
    t0 = time.time()
    r = requests.post(f"{AI}/graph/ingest", headers={"X-Internal-Token": TOKEN},
                      data={"agent_id": agent_a, "knowledge_base_id": str(uuid.uuid4()), "method": "structure",
                            "params": json.dumps({"size": 600, "min_size": 100})},
                      files={"file": ("aurora.txt", io.BytesIO(DOC.encode("utf-8")), "text/plain")}, timeout=300)
    assert r.status_code == 200, (r.status_code, r.text)
    ingest = r.json()
    print(f"graph ingest in {time.time() - t0:.1f}s: {ingest}")

    # --- chat that ---
    conv = rx._req("POST", "/conversations", token=buyer, json_body={"agent_id": agent_a})
    conv.raise_for_status()
    conv_id = conv.json()["id"]
    results = []
    for question, in_doc in QUESTIONS:
        res = _chat(conv_id, buyer, question)
        results.append((question, in_doc, res))
        print(f"\nQ: {question}\nA: {res['content']}\n   credit={res['credit']} model={res['model']}")

    # --- cach ly: B khong thay tai lieu cua A ---
    for aid, label in ((agent_a, "A"), (agent_b, "B")):
        q = requests.post(f"{AI}/graph/query", headers={"X-Internal-Token": TOKEN},
                          json={"agent_id": aid, "question": QUESTIONS[0][0], "top_k": 4}, timeout=30).json()
        print(f"graph/query agent {label}: {len(q['chunks'])} doan")
        if label == "B":
            assert q["chunks"] == [], "agent B nhan doan cua A!"
        else:
            assert q["chunks"], "agent A khong truy hoi duoc"

    # --- chi truy hoi (call_llm tat): mien phi ---
    cfg2 = dict(cfg, pipeline=[{"step": "call_llm", "enabled": False}])
    assert rx._req("PUT", f"/agents/{agent_a}/rag-config", token=creator, json_body=cfg2).status_code == 200
    conv2 = rx._req("POST", "/conversations", token=buyer, json_body={"agent_id": agent_a}).json()["id"]
    only = _chat(conv2, buyer, QUESTIONS[0][0])
    print(f"\nchi truy hoi: credit={only['credit']} model={only['model']}\n{only['content']}")
    assert only["credit"] == 0 and only["model"] == "retrieval-only"
    print("\nOK")


def _chat(conversation_id: str, token: str, text: str) -> dict:
    r = requests.post(f"{rx.BASE}/conversations/{conversation_id}/messages", json={"content": text},
                      headers={"Authorization": f"Bearer {token}", "Accept": "text/event-stream"},
                      stream=True, timeout=120)
    r.encoding = "utf-8"  # SSE khong khai charset: requests se doan latin-1 va lam hong tieng Viet
    event, content, done = None, "", None
    for line in r.iter_lines(decode_unicode=True):
        if not line:
            continue
        if line.startswith("event:"):
            event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data = json.loads(line.split(":", 1)[1].strip())
            if event == "chunk":
                content += data.get("delta", "")
            elif event == "done":
                done = data["message"]
                break
            elif event == "error":
                raise RuntimeError(data)
    r.close()
    assert done is not None, "khong nhan event done"
    return {"content": content, "credit": done.get("credit_charged"), "model": done.get("model_used")}


if __name__ == "__main__":
    main()
