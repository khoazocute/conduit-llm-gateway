package com.conduit.backendgateway.dto.agent;

import com.conduit.backendgateway.domain.rag.RagConfig;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.UUID;

/**
 * rag_config = null khi agent chua bat RAG. index_method chi doc: do he thong chon cho ca cot
 * kb_chunks.embedding (pgvector khong index rieng theo agent).
 */
public record RagConfigResponse(
        @JsonProperty("agent_id") UUID agentId,
        @JsonProperty("rag_config") RagConfig ragConfig,
        @JsonProperty("index_method") String indexMethod) {
}
