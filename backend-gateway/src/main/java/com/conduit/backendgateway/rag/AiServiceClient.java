package com.conduit.backendgateway.rag;

// Goi ai-service (Python, CLAUDE.md muc 3) de chia doan + embedding. ai-service tu goi LiteLLM.
public interface AiServiceClient {

    ChunkEmbeddingResult chunkAndEmbed(String fileName, byte[] data);

    // TASK-80: nhu tren nhung chia doan theo cau hinh RAG cua agent (method + params, ten cua ai-service).
    default ChunkEmbeddingResult chunkAndEmbed(
            String fileName, byte[] data, String method, java.util.Map<String, Object> params) {
        return chunkAndEmbed(fileName, data);
    }

    // TASK-57b: embedding cau hoi chat de truy hoi kb_chunks.
    QueryEmbedding embedQuery(String text);

    // TASK-80: buoc "phan tich cau hoi" - viet lai cau hoi thanh truy van tim kiem (1 luot gpt-4o-mini).
    default QueryRewrite analyzeQuery(String text) {
        throw new UnsupportedOperationException("analyzeQuery is not supported by this client");
    }
}
