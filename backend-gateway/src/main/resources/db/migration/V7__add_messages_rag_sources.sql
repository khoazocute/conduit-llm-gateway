-- Audit nguon truy hoi RAG cho tung cau tra loi: doan nao (file, so doan, khoang cach) da duoc dua vao ngu canh.
-- KHONG luu noi dung doan (tranh phinh bang; noi dung van o kb_chunks / Neo4j). NULL = khong dung RAG hoac khong co doan.
ALTER TABLE messages ADD COLUMN rag_sources jsonb;
