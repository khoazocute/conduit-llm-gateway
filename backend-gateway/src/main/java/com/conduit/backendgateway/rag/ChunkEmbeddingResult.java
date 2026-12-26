package com.conduit.backendgateway.rag;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;
import java.util.Map;

// Ket qua ai-service POST /chunk-embed (ai-service/main.py).
// methodUsed (K4): chunker THAT da chay - khac method gui di khi method = "auto".
public record ChunkEmbeddingResult(
        String model,
        @JsonProperty("prompt_tokens") Integer promptTokens,
        List<Chunk> chunks,
        @JsonProperty("method_used") String methodUsed) {

    public ChunkEmbeddingResult(String model, Integer promptTokens, List<Chunk> chunks) {
        this(model, promptTokens, chunks, null);
    }

    /**
     * K2b: context = tien to metadata (ten tai lieu + cac cap tieu de, ai-service chunk_context.py), metadata =
     * {heading, heading_path}, startChar/endChar = vi tri trong van ban da chuan hoa. ai-service cu khong gui -> null.
     */
    public record Chunk(
            int index,
            String text,
            List<Double> embedding,
            String context,
            Map<String, Object> metadata,
            @JsonProperty("start_char") Integer startChar,
            @JsonProperty("end_char") Integer endChar) {

        public Chunk(int index, String text, List<Double> embedding) {
            this(index, text, embedding, null, null, null, null);
        }
    }
}
