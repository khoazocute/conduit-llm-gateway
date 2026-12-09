-- K4/K3 (docs/tasks/2026-12-07/tasks.md muc 2.1, so V9 giu cho Khoa; V8 cua Hung: messages.grounded).
--
-- (1) conversation_id: file buyer dinh kem trong MOT hoi thoai (K3). NULL = tai lieu cua agent (creator tai len).
--     Co ca o kb_chunks (denormalized nhu agent_id) de truy van truy hoi loc thang tren kb_chunks:
--     tai lieu cua agent phai them dieu kien conversation_id IS NULL (tenant isolation, CLAUDE.md muc 7).
-- (2) chunking_used (K4): cach cat THAT da dung cho file, ghi luc upload va bo sung luc nap xong:
--     { "kb_type": "vector"|"graph"|"hybrid", "requested_method": "auto"|..., "method": "structure"|..., "params": {...} }
--     kb_type ghi lai kho da nap de XOA dung kho (creator co the doi kb_type sau khi tai len).
--     "method" chi co khi nap xong (auto -> chunker ai-service chon). NULL = file tai len truoc V9.
ALTER TABLE knowledge_bases ADD COLUMN conversation_id uuid REFERENCES conversations(id);
ALTER TABLE knowledge_bases ADD COLUMN chunking_used jsonb;
ALTER TABLE kb_chunks ADD COLUMN conversation_id uuid REFERENCES conversations(id);

CREATE INDEX idx_knowledge_bases_conversation_id ON knowledge_bases(conversation_id);
CREATE INDEX idx_kb_chunks_conversation_id ON kb_chunks(conversation_id);
