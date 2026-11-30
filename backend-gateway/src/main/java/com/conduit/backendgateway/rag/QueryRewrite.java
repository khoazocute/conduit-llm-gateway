package com.conduit.backendgateway.rag;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

/** Ket qua buoc "phan tich cau hoi" cua pipeline RAG (ai-service POST /analyze-query). */
@JsonIgnoreProperties(ignoreUnknown = true)
public record QueryRewrite(
        String query,
        String model,
        @JsonProperty("prompt_tokens") Integer promptTokens,
        @JsonProperty("completion_tokens") Integer completionTokens) {
}
