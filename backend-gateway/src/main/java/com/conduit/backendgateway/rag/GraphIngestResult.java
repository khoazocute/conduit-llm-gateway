package com.conduit.backendgateway.rag;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

/** Ket qua ai-service POST /graph/ingest (TASK-78). Token chi de ghi log chi phi trich quan he. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record GraphIngestResult(
        Integer chunks,
        Integer entities,
        Integer relations,
        @JsonProperty("failed_chunks") Integer failedChunks,
        String model,
        @JsonProperty("prompt_tokens") Integer promptTokens,
        @JsonProperty("completion_tokens") Integer completionTokens) {
}
