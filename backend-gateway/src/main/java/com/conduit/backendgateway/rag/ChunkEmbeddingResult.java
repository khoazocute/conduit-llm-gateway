package com.conduit.backendgateway.rag;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;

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

    public record Chunk(int index, String text, List<Double> embedding) {}
}
