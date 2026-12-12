package com.conduit.backendgateway.rag;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;

/** K2: ket qua ai-service POST /memory/extract - cac muc bo nho kem embedding. Token chi ghi log, khong tru credit. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record MemoryExtraction(
        List<Item> memories,
        String model,
        @JsonProperty("prompt_tokens") Integer promptTokens,
        @JsonProperty("completion_tokens") Integer completionTokens,
        @JsonProperty("embedding_tokens") Integer embeddingTokens) {

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Item(String content, List<Double> embedding) {
    }
}
