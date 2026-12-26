package com.conduit.backendgateway.rag;

// Goi ai-service (Python, CLAUDE.md muc 3) de chia doan + embedding. ai-service tu goi LiteLLM.
public interface AiServiceClient {

    ChunkEmbeddingResult chunkAndEmbed(String fileName, byte[] data);

    // TASK-80: nhu tren nhung chia doan theo cau hinh RAG cua agent (method + params, ten cua ai-service).
    default ChunkEmbeddingResult chunkAndEmbed(
            String fileName, byte[] data, String method, java.util.Map<String, Object> params) {
        return chunkAndEmbed(fileName, data);
    }

    // K2b: nhu tren; metadataPrefix = embedding "tien to metadata + noi dung" (ai-service van tra noi dung goc).
    default ChunkEmbeddingResult chunkAndEmbed(
            String fileName, byte[] data, String method, java.util.Map<String, Object> params, boolean metadataPrefix) {
        return chunkAndEmbed(fileName, data, method, params);
    }

    // TASK-78: nap tai lieu vao do thi (Neo4j): chia doan -> trich thuc the/quan he -> ghi do thi.
    // agentId lay tu dong knowledge_bases (server), khong tu noi dung nguoi dung.
    default GraphIngestResult graphIngest(
            String fileName, byte[] data, java.util.UUID agentId, java.util.UUID knowledgeBaseId,
            String method, java.util.Map<String, Object> params) {
        throw new UnsupportedOperationException("graphIngest is not supported by this client");
    }

    // Hybrid: don phan do thi cua MOT file (khi ghi kb_chunks that bai sau khi da nap do thi).
    default void graphDelete(java.util.UUID agentId, java.util.UUID knowledgeBaseId) {
        throw new UnsupportedOperationException("graphDelete is not supported by this client");
    }

    // TASK-78: truy hoi tu do thi cho MOT agent (khong goi LLM).
    default GraphQueryResult graphQuery(java.util.UUID agentId, String question, int topK) {
        throw new UnsupportedOperationException("graphQuery is not supported by this client");
    }

    // TASK-57b: embedding cau hoi chat de truy hoi kb_chunks.
    QueryEmbedding embedQuery(String text);

    // TASK-80: buoc "phan tich cau hoi" - viet lai cau hoi thanh truy van tim kiem (1 luot gpt-4o-mini).
    default QueryRewrite analyzeQuery(String text) {
        throw new UnsupportedOperationException("analyzeQuery is not supported by this client");
    }

    // K1: nhu tren, kem cac luot TRUOC cau hoi (rewrite_query use_history) de viet lai cau hoi noi tiep.
    default QueryRewrite analyzeQuery(String text, java.util.List<com.conduit.backendgateway.adapter.ChatTurn> history) {
        return analyzeQuery(text);
    }

    // K2: rut thong tin ben ve nguoi dung tu luot hoi dap vua xong (1 luot gpt-4o-mini + embedding cac muc).
    default MemoryExtraction extractMemories(
            java.util.List<com.conduit.backendgateway.adapter.ChatTurn> messages, java.util.List<String> known) {
        throw new UnsupportedOperationException("extractMemories is not supported by this client");
    }

    // H5: cau hoi goi y sau cau tu choi (1 luot gpt-4o-mini). excerpts = cac doan gan nhat cua tai lieu agent.
    default SuggestedQuestions suggestQuestions(String question, java.util.List<String> excerpts) {
        throw new UnsupportedOperationException("suggestQuestions is not supported by this client");
    }

    // K1: tom tat cuon chieu (1 luot gpt-4o-mini). previousSummary null = chua co tom tat.
    default ConversationSummary summarize(
            String previousSummary, java.util.List<com.conduit.backendgateway.adapter.ChatTurn> messages) {
        throw new UnsupportedOperationException("summarize is not supported by this client");
    }
}
