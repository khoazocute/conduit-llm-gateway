-- TASK-75 (index): vector index cho kb_chunks.embedding, chon theo LUAT DA DANG KY TRUOC
-- (docs/tasks/2026-11-16/log-khoa.md, ban dang ky muc B; ket qua: experiments/rag/results/index-npy-20261204-205420/).
--
-- Do tren BEIR-FiQA (76.773 doan, 648 cau hoi test, 50 agent mo phong theo Zipf), truy van LOC THEO AGENT nhu Conduit:
-- trong cac cau hinh co recall@10 >= 0,95 va khong tra thieu ket qua, HNSW (m = 16, ef_construction = 64,
-- ef_search = 40, iterative_scan = relaxed_order) co p95 thap nhat: recall@10 0,985, p95 21,9 ms
-- (khong index: p95 112 ms).
--
-- HAI DIEU KIEN DI KEM (khong co thi HNSW + WHERE agent_id tra THIEU ket qua o ~25% truy van):
--   1. hnsw.iterative_scan = relaxed_order cho moi ket noi (application.yml, hikari connection-init-sql);
--      hnsw.ef_search de mac dinh cua pgvector (40).
--   2. Truy van sap lai thu tu o truy van ngoai (KnowledgeBaseRepository.findNearestChunks), theo README pgvector.
CREATE INDEX idx_kb_chunks_embedding_hnsw ON kb_chunks
    USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);
