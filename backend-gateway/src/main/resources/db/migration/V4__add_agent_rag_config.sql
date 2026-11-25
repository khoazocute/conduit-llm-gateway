-- TASK-79 (D21, dong gop 2): cau hinh RAG cua tung agent, creator chon tren giao dien.
-- Hop dong chung voi nhanh cua Khoa (docs/tasks/2026-11-16/tasks.md muc 7):
--   { "kb_type": "vector"|"graph",
--     "chunking": { "method": "...", "params": { ... } },
--     "top_k": 5,
--     "pipeline": [ { "step": "...", "enabled": true }, ... ] }
-- NULL = agent khong dung RAG -> chat giu nguyen hanh vi cu.
-- Phuong phap index (none/ivfflat/hnsw) KHONG nam o day: pgvector tao index cho ca cot
-- kb_chunks.embedding, khong tach theo agent duoc -> index la cau hinh cap he thong.
-- Danh sach gia tri hop le cua method/step kiem o tang ung dung (RagConfigOptions);
-- CHECK duoi day chi chan gia tri kb_type sai neu ai do ghi thang vao DB.
-- Thu tu migration: Hung V4 (bang agents), Khoa V5 (kb_chunks).
ALTER TABLE agents ADD COLUMN rag_config jsonb;

ALTER TABLE agents ADD CONSTRAINT chk_agents_rag_config_kb_type
    CHECK (rag_config IS NULL OR rag_config->>'kb_type' IN ('vector', 'graph'));
