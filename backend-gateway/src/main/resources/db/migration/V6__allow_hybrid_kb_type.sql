-- Kho "hybrid" (nap vao ca pgvector va Neo4j, truy hoi gop bang RRF): mo rong CHECK cua V4 (vector, graph).
ALTER TABLE agents DROP CONSTRAINT chk_agents_rag_config_kb_type;
ALTER TABLE agents ADD CONSTRAINT chk_agents_rag_config_kb_type
    CHECK (rag_config IS NULL OR rag_config->>'kb_type' IN ('vector', 'graph', 'hybrid'));
